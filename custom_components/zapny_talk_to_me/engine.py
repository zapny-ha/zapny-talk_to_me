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

from .const import QUIET_DEFAULT, QUIET_MORNING, QUIET_SPEAK, UNAVAILABLE_GRACE
from .forecast import async_weather_today
from .templates import (
    CHECK,
    FINISHED,
    MOMENT,
    TEMPLATES,
    TODAY,
    TOMORROW,
    UNKNOWN,
    entity_problem,
    plain,
)

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

# How long to wait before asking a calendar again when it does not answer.
CALENDAR_RETRY = timedelta(minutes=5)
# What the day will be like is no news in the afternoon.
TODAY_LATE = timedelta(hours=2)

# Somebody who rings three times still rings once.
MOMENT_PAUSE = timedelta(seconds=30)


def parse_date(value: str) -> date | None:
    """Return the local date of a sensor state."""
    if parsed := dt_util.parse_datetime(value):
        return dt_util.as_local(parsed).date() if parsed.tzinfo else parsed.date()
    return dt_util.parse_date(value)


def parse_time(value: str) -> time:
    """Return a time from "19:00"."""
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def in_window(moment: datetime, start: str, end: str) -> bool:
    """Is the local time between start and end, also across midnight?"""
    return in_hours(f"{dt_util.as_local(moment):%H:%M}", start, end)


def in_hours(value: str, start: str, end: str) -> bool:
    """Is a time such as "07:00" between start and end?"""
    now = parse_time(value)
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
        self.template = TEMPLATES[alert["template"]]
        self.entities = [alert["entity_id"], *alert["others"]]
        self.active = False
        self._last_moment: datetime | None = None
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
        watched = list(self.entities)
        if self.template.away:
            watched += self.hass.states.async_entity_ids("person")
        if self.template.daylight or self.template.dark:
            watched.append("sun.sun")
        if self.alert["second"]:
            watched.append(self.alert["second"])
        if self.template.kind not in (TOMORROW, TODAY):
            self._unsub_state = async_track_state_change_event(
                self.hass, watched, self._state_changed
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
    def _state_changed(self, event: Event) -> None:
        if self.template.kind != MOMENT:
            self.evaluate()
        elif self._happened(event):
            self._announce_moment()

    @callback
    def evaluate(self) -> None:
        """Look at the world and decide what to do next."""
        self._cancel_timer()
        kind = self.template.kind
        if kind in (TOMORROW, TODAY):
            self._evaluate_asked()
        elif kind == CHECK:
            self._evaluate_check()
        elif kind == FINISHED:
            self._evaluate_finished()
        elif kind != MOMENT:
            self._evaluate_state()

    # -- something is not right --------------------------------------------

    def _away(self) -> bool | None:
        """Is nobody home? None when Home Assistant cannot tell."""
        states = [state.state for state in self.hass.states.async_all("person")]
        if "home" in states:
            return False
        if not states or any(state in UNKNOWN for state in states):
            return None
        return True

    def _circumstances(self) -> bool | None:
        """Is everything else true that the alert needs?"""
        checks: list[bool | None] = []
        if self.template.away:
            checks.append(self._away())
        if self.template.daylight or self.template.dark:
            sun = self.hass.states.get("sun.sun")
            wanted = "above_horizon" if self.template.daylight else "below_horizon"
            checks.append(sun.state == wanted if sun else None)
        if self.template.second and self.alert["second"]:
            state = self.hass.states.get(self.alert["second"])
            if state is None or state.state in UNKNOWN:
                checks.append(None)
            else:
                checks.append(self.template.second[1](state))
        if False in checks:
            return False
        return None if None in checks else True

    def _look(self) -> tuple[bool | None, list[str]]:
        """Return whether there is a problem, and with which devices."""
        record = self.manager.runtime.get(self.alert["id"], {})
        before = record.get("who", [])
        answers = {
            entity_id: entity_problem(
                self.alert["template"],
                self.hass.states.get(entity_id),
                self.alert["threshold"],
                was=entity_id in before,
            )
            for entity_id in self.entities
        }
        who = [entity_id for entity_id, answer in answers.items() if answer]
        circumstances = self._circumstances()
        if circumstances is False:
            return False, []
        if who:
            return circumstances, who
        # A device that only stopped answering has not been put right.
        watched = before or self.entities
        return (
            None if any(answers[e] is None for e in watched if e in answers) else False
        ), []

    def _evaluate_state(self, end: datetime | None = None) -> None:
        now = dt_util.utcnow()
        problem, who = self._look()

        if problem is None:
            # Unavailable is not open. Say nothing, but remember where we were.
            if self.manager.runtime.get(self.alert["id"]):
                self.record.setdefault("lost", now.timestamp())
                self.manager.save_runtime()
            return

        if not problem:
            self._reset()
            return

        record = self.record
        lost = record.pop("lost", None)
        if lost and now.timestamp() - lost > UNAVAILABLE_GRACE:
            # Away for too long to claim that it was open the whole time.
            self.manager.announcer.clear(self.alert)
            day = record.get("day")
            record.clear()
            if day:
                record["day"] = day
        if "since" not in record:
            record.update(since=self._since(who, now), count=0, last=None)
        elif self.template.joins and set(who) - set(record.get("who", who)):
            # Another device has the same problem, so it is worth saying again.
            record.update(since=now.timestamp(), count=0, last=None)
        record["who"] = who
        self.manager.save_runtime()
        self._set_active(True)
        self._announce_or_wait(
            now,
            dt_util.utc_from_timestamp(record["since"])
            + timedelta(seconds=self.alert["delay"]),
            end,
        )

    def _since(self, who: list[str], now: datetime) -> float:
        """Return since when it lasts, as far as Home Assistant knows."""
        simple = not (
            self.template.away
            or self.template.daylight
            or self.template.dark
            or self.template.second
            or self.template.side
            or len(who) != 1
        )
        state = self.hass.states.get(who[0])
        if not simple or state is None:
            return now.timestamp()
        return min(state.last_changed, now).timestamp()

    # -- something is not right in the evening ------------------------------

    def _evaluate_check(self) -> None:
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
        if "since" not in self.record and self._look()[0] is not True:
            # All is well; what somebody opens later is not our business.
            self.record.update(day=today.isoformat(), skip=True)
            self.manager.save_runtime()
            self._schedule(self._midnight(today))
            return
        self.record["day"] = today.isoformat()
        self._evaluate_state(self._midnight(today))
        if not self.active and "since" not in self.manager.runtime.get(
            self.alert["id"], {}
        ):
            self.record.update(day=today.isoformat(), skip=True)
            self.manager.save_runtime()
        if self._unsub_timer is None:
            self._schedule(self._midnight(today))

    # -- a machine is done ---------------------------------------------------

    def _evaluate_finished(self) -> None:
        now = dt_util.utcnow()
        working, _who = self._look()
        if working is None:
            return
        record = self.manager.runtime.get(self.alert["id"], {})
        if working:
            if not record.get("ran"):
                self._reset()
                self.record["ran"] = True
            else:
                # Still working, or only a pause between two phases.
                for key in ("since", "count", "last"):
                    self.record.pop(key, None)
            self._set_active(False)
            self.manager.save_runtime()
            return
        if not record.get("ran"):
            return
        if "since" not in record:
            record.update(since=now.timestamp(), count=0, last=None)
        self.manager.save_runtime()
        self._announce_or_wait(
            now,
            dt_util.utc_from_timestamp(record["since"])
            + timedelta(seconds=self.alert["delay"]),
        )
        self._set_active(record["count"] > 0)
        if record["count"] >= self.alert["repeat_count"] and not record.get("morning"):
            # Everybody was told. Keep what is on screens and phones.
            for key in ("ran", "since", "last"):
                record.pop(key, None)
            self._set_active(False)
            self.manager.save_runtime()

    # -- something has just happened -----------------------------------------

    def _happened(self, event: Event) -> bool:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state in UNKNOWN:
            return False
        now = dt_util.utcnow()
        if new.domain == "event":
            # The state is the time of the last ring, also after a restart.
            moment = dt_util.parse_datetime(new.state)
            return bool(
                moment
                and abs((now - moment).total_seconds()) < 10
                and (old is None or old.state != new.state)
            )
        if old is None or old.state in UNKNOWN:
            return False
        return self.template.problem(new) and not self.template.problem(old)

    def _announce_moment(self) -> None:
        now = dt_util.utcnow()
        if self._last_moment and now - self._last_moment < MOMENT_PAUSE:
            return
        window = self.alert["window"]
        if window and not in_window(now, window["from"], window["to"]):
            return
        if self._is_day_off(now):
            return
        self._last_moment = now
        self.manager.announcer.announce(self.alert, seconds=0, quiet=self.is_quiet(now))

    # -- a calendar or a forecast is asked once a day -----------------------

    def _evaluate_asked(self) -> None:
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
            self._set_active(True)
            self._announce_or_wait(now, now, self._midnight(today))
            return
        if self.template.kind == TODAY and now > start + TODAY_LATE:
            self.record.update(day=today.isoformat(), skip=True)
            self.manager.save_runtime()
            self._schedule(self._midnight(today))
            return
        self.manager.create_task(self._ask(today), "ask")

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

    async def _ask(self, today: date) -> None:
        try:
            value = None
            if self.template.kind == TODAY:
                found, value = await async_weather_today(
                    self.hass, self.alert, dt_util.utcnow()
                )
                event = "" if found else None
            else:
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
                value=value,
                count=0,
                last=None,
            )
        self.manager.save_runtime()
        self.evaluate()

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
        window = self.alert["window"]
        # Longer than any school break.
        for _ in range(200):
            if self._is_day_off(due):
                due = self._midnight(dt_util.as_local(due).date())
            elif window and not in_window(due, window["from"], window["to"]):
                due = next_time(due, window["from"])
            else:
                return due
        return due

    def _is_day_off(self, moment: datetime) -> bool:
        """Is it a weekend, a holiday or a break the alert leaves out?"""
        return self.manager.days.is_skipped(
            dt_util.as_local(moment).date(), self.alert["skip_days"]
        )

    def _morning_due(self, now: datetime) -> bool:
        return (
            bool(self.record.get("morning"))
            and not self.is_quiet(now)
            and not self._is_day_off(now)
        )

    def _announce(self, now: datetime) -> None:
        record = self.record
        quiet = self.is_quiet(now)
        catching_up = record.pop("morning", False) and not quiet
        if quiet and (
            self.quiet_policy() == QUIET_MORNING and self.template.kind != TOMORROW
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
            value=record.get("value"),
            who=record.get("who"),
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
