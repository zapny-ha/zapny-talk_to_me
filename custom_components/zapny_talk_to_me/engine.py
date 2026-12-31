"""Decide when an alert should be announced.

One runner watches one alert. It only decides; speaking is the job of the
announcer. What has already been said is remembered across restarts.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .catalog import parse_date, plain
from .const import QUIET_DEFAULT, QUIET_MORNING, QUIET_SPEAK, UNAVAILABLE_GRACE

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

# How long to wait before asking a calendar again when it does not answer.
CALENDAR_RETRY = timedelta(minutes=5)


def parse_time(value: str) -> time:
    """Return a time from "19:00"."""
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def in_window(moment: datetime, start: str, end: str) -> bool:
    """Is the local time between start and end, also across midnight?"""
    now = dt_util.as_local(moment).time().replace(tzinfo=None)
    first, last = parse_time(start), parse_time(end)
    if first == last:
        return True
    if first < last:
        return first <= now < last
    return now >= first or now < last


def local_moment(day: date, value: str) -> datetime:
    """Return the UTC moment of a local time on a day."""
    return dt_util.as_utc(
        datetime.combine(day, parse_time(value), dt_util.get_default_time_zone())
    )


def next_time(moment: datetime, value: str) -> datetime:
    """Return the first moment after `moment` with the given local time."""
    day = dt_util.as_local(moment).date()
    candidate = local_moment(day, value)
    if candidate <= moment:
        candidate = local_moment(day + timedelta(days=1), value)
    return candidate


class Runner:
    """Watch one alert."""

    def __init__(self, hass: HomeAssistant, manager: Manager, alert: dict) -> None:
        """Prepare; nothing is watched before start()."""
        self.hass = hass
        self.manager = manager
        self.alert = alert
        self.active = False
        self._unsub_state: CALLBACK_TYPE | None = None
        self._unsub_timer: CALLBACK_TYPE | None = None

    # -- what is remembered ------------------------------------------------

    @property
    def record(self) -> dict[str, Any]:
        """Return what is remembered about the current event."""
        return self.manager.runtime.setdefault(self.alert["id"], {})

    def _reset(self) -> None:
        """The problem is gone: forget it and take back what is on screens."""
        if self.manager.runtime.get(self.alert["id"]):
            self.manager.announcer.clear(self.alert)
            self.manager.save_runtime()
        self.manager.runtime.pop(self.alert["id"], None)
        self._set_active(False)

    def _set_active(self, active: bool) -> None:
        if self.active != active:
            self.active = active
            self.manager.notify_alert(self.alert["id"])

    @property
    def since(self) -> datetime | None:
        """Return since when the problem lasts."""
        value = self.manager.runtime.get(self.alert["id"], {}).get("since")
        return dt_util.utc_from_timestamp(value) if value else None

    # -- life cycle --------------------------------------------------------

    @callback
    def start(self) -> None:
        """Start watching and look at the current state."""
        if self.alert["template"] != "waste":
            self._unsub_state = async_track_state_change_event(
                self.hass, self.alert["entity_id"], self._state_changed
            )
        self.evaluate()

    @callback
    def stop(self, *, forget: bool = False) -> None:
        """Stop watching. With forget, act as if the problem never happened."""
        if self._unsub_state:
            self._unsub_state()
            self._unsub_state = None
        self._cancel_timer()
        if forget:
            self._reset()

    @callback
    def _cancel_timer(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None

    @callback
    def _schedule(self, moment: datetime, action: Callable | None = None) -> None:
        self._cancel_timer()

        @callback
        def fire(_now: datetime) -> None:
            self._unsub_timer = None
            (action or self.evaluate)()

        self._unsub_timer = async_track_point_in_utc_time(self.hass, fire, moment)

    @callback
    def _state_changed(self, _event: Event) -> None:
        self.evaluate()

    @callback
    def evaluate(self) -> None:
        """Look at the world and decide what to do next."""
        self._cancel_timer()
        if self.alert["template"] == "waste":
            self._evaluate_waste()
        else:
            self._evaluate_state()

    # -- something is open -------------------------------------------------

    def _is_open(self) -> bool | None:
        """Return None when the device does not say."""
        state = self.hass.states.get(self.alert["entity_id"])
        if state is None or state.state in ("unavailable", "unknown"):
            return None
        if state.domain == "cover":
            return state.state != "closed"
        return state.state == "on"

    def _evaluate_state(self) -> None:
        now = dt_util.utcnow()
        is_open = self._is_open()

        if is_open is None:
            # Unavailable is not open. Say nothing, but remember where we were.
            if self.manager.runtime.get(self.alert["id"]):
                self.record.setdefault("lost", now.timestamp())
                self.manager.save_runtime()
            return

        if not is_open:
            self._reset()
            return

        record = self.record
        lost = record.pop("lost", None)
        if lost and now.timestamp() - lost > UNAVAILABLE_GRACE:
            # Away for too long to claim that it was open the whole time.
            self.manager.announcer.clear(self.alert)
            record.clear()
        if "since" not in record:
            state = self.hass.states.get(self.alert["entity_id"])
            record.update(
                since=min(state.last_changed, now).timestamp(), count=0, last=None
            )
        self.manager.save_runtime()
        self._set_active(True)
        self._announce_or_wait(
            now,
            dt_util.utc_from_timestamp(record["since"])
            + timedelta(seconds=self.alert["delay"]),
        )

    # -- bins are collected tomorrow ---------------------------------------

    def _evaluate_waste(self) -> None:
        now = dt_util.utcnow()
        today = dt_util.as_local(now).date()
        start = local_moment(today, self.alert["at"])

        if self.record.get("day") not in (None, today.isoformat()):
            self._reset()
        if now < start:
            self._reset()
            self._schedule(start)
            return
        if self.record.get("skip"):
            self._schedule(self._midnight(today))
            return
        if "event" in self.record:
            self._continue_waste(now, today)
            return
        self.manager.create_task(self._ask_waste(today), "waste")

    @staticmethod
    def _midnight(today: date) -> datetime:
        return local_moment(today + timedelta(days=1), "00:00")

    @callback
    def skip_today(self) -> None:
        """Do not remind right now only because the alert was just set up."""
        now = dt_util.utcnow()
        today = dt_util.as_local(now).date()
        if now >= local_moment(today, self.alert["at"]):
            self.record.update(day=today.isoformat(), skip=True)
            self.manager.save_runtime()

    async def _ask_waste(self, today: date) -> None:
        try:
            event = await async_waste_event(self.hass, self.alert, today)
        except HomeAssistantError as err:
            _LOGGER.debug("%s did not answer: %s", self.alert["entity_id"], err)
            if self.manager.is_running(self):
                self._schedule(dt_util.utcnow() + CALENDAR_RETRY)
            return
        # The alert may have been changed or switched off in the meantime.
        if not self.manager.is_running(self):
            return
        now = dt_util.utcnow()
        if dt_util.as_local(now).date() != today:
            self.evaluate()
            return
        if event is None:
            self.record.update(day=today.isoformat(), skip=True)
        else:
            self.record.update(
                day=today.isoformat(),
                since=now.timestamp(),
                event=event,
                count=0,
                last=None,
            )
        self.manager.save_runtime()
        self.evaluate()

    def _continue_waste(self, now: datetime, today: date) -> None:
        self._set_active(True)
        self._announce_or_wait(now, now, self._midnight(today))

    # -- common ------------------------------------------------------------

    def quiet_policy(self) -> str:
        """Return what this alert does at night."""
        if self.alert["quiet"] != QUIET_DEFAULT:
            return self.alert["quiet"]
        return self.manager.settings["quiet"]["policy"]

    def is_quiet(self, now: datetime) -> bool:
        """Should speakers and screens stay calm now?"""
        quiet = self.manager.settings["quiet"]
        return (
            quiet["enabled"]
            and self.quiet_policy() != QUIET_SPEAK
            and in_window(now, quiet["from"], quiet["to"])
        )

    def _announce_or_wait(
        self, now: datetime, first: datetime, end: datetime | None = None
    ) -> None:
        """Announce if it is time, and plan the next look."""
        record = self.record
        if self._next_due(record, first, now) <= now or self._morning_due(now):
            self._announce(now)

        moments = [self._next_due(record, first, now)]
        if record.get("morning"):
            quiet = self.manager.settings["quiet"]
            moments.append(next_time(now, quiet["to"]))
        if end:
            moments.append(end)
        if (moment := min(moments)) < datetime.max.replace(tzinfo=dt_util.UTC):
            self._schedule(moment)

    def _next_due(self, record: dict, first: datetime, now: datetime) -> datetime:
        if record["count"] >= self.alert["repeat_count"]:
            return datetime.max.replace(tzinfo=dt_util.UTC)
        due = first
        if record["last"]:
            due = dt_util.utc_from_timestamp(record["last"]) + timedelta(
                seconds=self.alert["repeat_interval"]
            )
        due = max(due, now)
        if (window := self.alert["window"]) and not in_window(
            due, window["from"], window["to"]
        ):
            due = next_time(due, window["from"])
        return due

    def _morning_due(self, now: datetime) -> bool:
        return bool(self.record.get("morning")) and not self.is_quiet(now)

    def _announce(self, now: datetime) -> None:
        record = self.record
        quiet = self.is_quiet(now)
        catching_up = record.pop("morning", False) and not quiet
        if quiet and (
            self.quiet_policy() == QUIET_MORNING and self.alert["template"] != "waste"
        ):
            # "Tomorrow" would be wrong in the morning, so bins are left out.
            record["morning"] = True
        if record["count"] < self.alert["repeat_count"]:
            record["count"] += 1
        record["last"] = now.timestamp()
        # Switch the screens only once, not with every repetition.
        navigate = not quiet and not record.get("navigated")
        if navigate:
            record["navigated"] = True
        self.manager.save_runtime()
        self.manager.announcer.announce(
            self.alert,
            seconds=now.timestamp() - record["since"],
            event=record.get("event", ""),
            quiet=quiet,
            navigate=navigate,
            # The phone already got it during the night.
            phones=not catching_up,
        )


async def async_waste_event(
    hass: HomeAssistant, alert: dict[str, Any], today: date
) -> str | None:
    """Return what is collected tomorrow, or None."""
    entity_id = alert["entity_id"]
    tomorrow = today + timedelta(days=1)
    state = hass.states.get(entity_id)
    if state is None or state.state == "unavailable":
        raise HomeAssistantError(f"{entity_id} is not available")

    if state.domain == "sensor":
        return state.name if parse_date(state.state) == tomorrow else None

    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": entity_id,
            "start_date_time": local_moment(tomorrow, "00:00"),
            "end_date_time": local_moment(tomorrow + timedelta(days=1), "00:00"),
        },
        blocking=True,
        return_response=True,
    )
    words = [plain(word).strip() for word in alert["filter"].split(",")]
    words = [word for word in words if word]
    names = []
    for event in response.get(entity_id, {}).get("events", []):
        # Only what starts tomorrow, not a holiday that lasts the whole week.
        if parse_date(str(event["start"])) != tomorrow:
            continue
        name = event.get("summary") or ""
        if words and not any(word in plain(name) for word in words):
            continue
        if name not in names:
            names.append(name)
    return ", ".join(names) if names else None
