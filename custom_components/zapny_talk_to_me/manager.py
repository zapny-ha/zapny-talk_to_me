"""Keep alerts and settings, and run what is switched on."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CALLBACK_TYPE, CoreState, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .announcer import Announcer
from .const import STORAGE_KEY_CONFIG, STORAGE_KEY_RUNTIME, STORAGE_VERSION
from .days import Days
from .engine import Runner
from .languages import pick_language
from .models import ALERT_SCHEMA, SCREEN_SCHEMA, SETTINGS_SCHEMA, validate_alert
from .templates import CHECK, TEMPLATES, TODAY, TOMORROW
from .texts import example_event, uses_place
from .usage import async_find_unused
from .voices import speaks, voice_languages

_LOGGER = logging.getLogger(__name__)

# A change of these means that a new problem is being watched.
WATCHED = ("template", "entity_id", "others", "second", "threshold", "at", "filter")

DAY = 86400
# A browser that lost its memory comes back as a new screen; forget the old one.
FORGET_SCREEN = 30 * DAY


class Manager:
    """The heart of the integration."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Prepare an empty home."""
        self.hass = hass
        self.entry = entry
        self.settings: dict[str, Any] = SETTINGS_SCHEMA({})
        self.alerts: dict[str, dict[str, Any]] = {}
        self.runtime: dict[str, dict[str, Any]] = {}
        self.screens: dict[str, dict[str, Any]] = {}
        self.announcer = Announcer(hass, self)
        self.days = Days(hass, self)
        self._runners: dict[str, Runner] = {}
        self._config_store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY_CONFIG)
        self._runtime_store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY_RUNTIME)
        self._listeners: set[Callable[[str | None], None]] = set()
        self.stop_listeners: set[Callable[[], None]] = set()
        self._started = False
        self.unused: set[str] = set()
        self._looked = 0.0
        self._unsub_days: CALLBACK_TYPE | None = None

    # -- life cycle --------------------------------------------------------

    async def async_load(self) -> None:
        """Read what was saved."""
        stored = await self._config_store.async_load() or {}
        try:
            self.settings = SETTINGS_SCHEMA(stored.get("settings", {}))
        except vol.Invalid as err:
            _LOGGER.error("Saved settings are not valid, using defaults: %s", err)
        for data in stored.get("alerts", []):
            try:
                alert = ALERT_SCHEMA(data)
            except vol.Invalid as err:
                _LOGGER.error("A saved alert is not valid and is skipped: %s", err)
                continue
            self.alerts[alert["id"]] = alert
        for data in stored.get("screens", []):
            try:
                screen = SCREEN_SCHEMA(data)
            except vol.Invalid as err:
                _LOGGER.error("A saved screen is not valid and is skipped: %s", err)
                continue
            self.screens[screen["id"]] = screen
        self._forget_old_screens()
        runtime = (await self._runtime_store.async_load() or {}).get("alerts", {})
        self.runtime = {
            alert_id: record
            for alert_id, record in runtime.items()
            if alert_id in self.alerts
        }
        await self.days.async_refresh()
        self._plan_days()

    @callback
    def _plan_days(self) -> None:
        """Look at the calendars again later, sooner if one did not answer."""

        async def again(_now: Any) -> None:
            self._unsub_days = None
            await self.async_refresh_days()

        if self._unsub_days:
            self._unsub_days()
        self._unsub_days = async_call_later(
            self.hass, 300 if self.days.incomplete else 6 * 3600, again
        )

    async def async_refresh_days(self) -> None:
        """Read holidays and breaks again and let the alerts know."""
        before = {kind: dict(days) for kind, days in self.days.found.items()}
        await self.days.async_refresh()
        self._plan_days()
        if before != self.days.found:
            for runner in list(self._runners.values()):
                if runner.alert["skip_days"]:
                    runner.evaluate()
            self.notify_alert(None)

    @callback
    def async_start(self) -> None:
        """Start watching once all devices had a chance to appear."""
        if self.hass.state is CoreState.running:
            self._start_all()
            return

        @callback
        def started(_event: Any) -> None:
            self._start_all()

        self.entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STARTED, started)
        )

    @callback
    def _start_all(self) -> None:
        self._started = True
        for alert_id in self.alerts:
            self._sync(alert_id)

    async def async_stop(self) -> None:
        """Stop watching, but remember what was said."""
        if self._unsub_days:
            self._unsub_days()
            self._unsub_days = None
        self._started = False
        for runner in self._runners.values():
            runner.stop()
        self._runners.clear()
        self.announcer.stop()
        for listener in list(self.stop_listeners):
            listener()
        self.stop_listeners.clear()
        await self._runtime_store.async_save({"alerts": self.runtime})

    async def async_remove_data(self) -> None:
        """Delete everything that was saved."""
        await self._config_store.async_remove()
        await self._runtime_store.async_remove()

    @callback
    def create_task(self, coro: Coroutine, name: str) -> None:
        """Run something in the background until the integration is unloaded."""
        self.entry.async_create_background_task(
            self.hass, coro, f"zapny_talk_to_me {name}"
        )

    # -- runners -----------------------------------------------------------

    def is_running(self, runner: Runner) -> bool:
        """Is this runner still the current one?"""
        return self._runners.get(runner.alert["id"]) is runner

    def is_active(self, alert_id: str) -> bool:
        """Is the problem there right now?"""
        runner = self._runners.get(alert_id)
        return bool(runner and runner.active)

    def runner(self, alert_id: str) -> Runner | None:
        """Return the runner of an alert that is switched on."""
        return self._runners.get(alert_id)

    @callback
    def _sync(self, alert_id: str, *, fresh: bool = False) -> None:
        """Make the runner match the alert."""
        if not self._started:
            return
        alert = self.alerts.get(alert_id)
        wanted = bool(alert and alert["enabled"] and self.settings["enabled"])
        old = self._runners.pop(alert_id, None)
        if old:
            old.stop(forget=fresh or not wanted)
        if not wanted:
            self.runtime.pop(alert_id, None)
            return
        runner = Runner(self.hass, self, alert)
        if old:
            runner.active = old.active
        self._runners[alert_id] = runner
        if fresh and TEMPLATES[alert["template"]].kind in (CHECK, TODAY, TOMORROW):
            # A restart in the evening must still remind; setting up must not.
            runner.skip_today()
        runner.start()

    # -- changes -----------------------------------------------------------

    async def async_save_alert(self, data: dict[str, Any]) -> dict[str, Any]:
        """Add or change an alert. A new one is always switched off."""
        alert = validate_alert(data)
        old = self.alerts.get(alert["id"])
        alert["enabled"] = old["enabled"] if old else False
        alert["language"] = alert["language"] or self.language
        self.alerts[alert["id"]] = alert
        await self._async_save_config()
        fresh = old is None or any(old[key] != alert[key] for key in WATCHED)
        self._sync(alert["id"], fresh=fresh)
        self.notify_alert(None)
        return alert

    async def async_delete_alert(self, alert_id: str) -> None:
        """Delete an alert."""
        if alert_id not in self.alerts:
            return
        alert = self.alerts[alert_id]
        if runner := self._runners.pop(alert_id, None):
            runner.stop(forget=True)
        del self.alerts[alert_id]
        self.announcer.clear(alert)
        await self._async_save_config()
        self.notify_alert(None)

    async def async_set_enabled(self, alert_id: str | None, enabled: bool) -> None:
        """Switch one alert, or all of them."""
        if alert_id is None:
            if self.settings["enabled"] == enabled:
                return
            self.settings = {**self.settings, "enabled": enabled}
            changed = list(self.alerts)
        else:
            alert = self.alerts[alert_id]
            if alert["enabled"] == enabled:
                return
            if enabled:
                validate_alert(alert)
            self.alerts[alert_id] = {**alert, "enabled": enabled}
            changed = [alert_id]
        await self._async_save_config()
        for item in changed:
            self._sync(item, fresh=True)
        self.notify_alert(None)

    async def async_save_settings(self, data: dict[str, Any]) -> None:
        """Change the settings, apart from the main switch."""
        old, language = self.settings, self.language
        self.settings = SETTINGS_SCHEMA({**data, "enabled": old["enabled"]})
        if language != self.language:
            # Alerts from older versions do not know their language yet.
            self.alerts = {
                alert_id: {**alert, "language": alert["language"] or language}
                for alert_id, alert in self.alerts.items()
            }
        await self._async_save_config()
        if any(old[key] != self.settings[key] for key in ("days", "language")):
            await self.days.async_refresh()
            self._plan_days()
        for alert_id in self.alerts:
            self._sync(alert_id)
        self.notify_alert(None)

    async def _async_save_config(self) -> None:
        await self._config_store.async_save(
            {
                "settings": self.settings,
                "alerts": list(self.alerts.values()),
                "screens": list(self.screens.values()),
            }
        )

    # -- screens that may switch views --------------------------------------

    async def async_set_screen(
        self, screen_id: str, *, allowed: bool, name: str = "", hint: str = ""
    ) -> None:
        """Remember what a screen allows and how people call it."""
        old = self.screens.get(screen_id)
        now = dt_util.utcnow().timestamp()
        if old is None and not allowed:
            return  # Nobody needs a list of all browsers in the home.
        new = SCREEN_SCHEMA(
            {
                "id": screen_id,
                "name": name.strip() or (old["name"] if old else hint) or screen_id,
                "allowed": allowed,
                "seen": now,
            }
        )
        same = old and {**new, "seen": 0} == {**old, "seen": 0}
        if same and now - old["seen"] < DAY:
            return
        self.screens[screen_id] = new
        self._forget_old_screens()
        await self._async_save_config()
        self.notify_alert(None)

    def _forget_old_screens(self) -> None:
        wanted = {
            screen_id
            for alert in self.alerts.values()
            for screen_id in alert["screens"] or ()
        }
        oldest = dt_util.utcnow().timestamp() - FORGET_SCREEN
        self.screens = {
            screen_id: screen
            for screen_id, screen in self.screens.items()
            if screen["seen"] > oldest or screen_id in wanted
        }

    def describe_screens(self) -> list[dict[str, Any]]:
        """Return the screens an alert may pick from."""
        return sorted(
            (
                {
                    "id": screen["id"],
                    "name": screen["name"],
                    "allowed": screen["allowed"],
                    "active": self.announcer.is_connected(screen["id"]),
                }
                for screen in self.screens.values()
            ),
            key=lambda item: item["name"].lower(),
        )

    @callback
    def save_runtime(self) -> None:
        """Remember soon what was said."""
        self._runtime_store.async_delay_save(lambda: {"alerts": self.runtime}, 1)

    @callback
    def test_alert(self, alert: dict[str, Any], *, only_speakers: bool = False) -> None:
        """Announce now, also at night and when the alert is switched off."""
        record = self.runtime.get(alert["id"], {})
        event = record.get("event")
        value = record.get("value")
        if value is None and TEMPLATES[alert["template"]].kind == TODAY:
            value = alert["threshold"]  # "Up to -2 degrees today" would sound odd.
        if not event:
            kind = "waste" if alert["template"] == "waste" else "event"
            event = example_event(kind, self.language)
        self.announcer.announce(
            alert,
            seconds=max(alert["delay"], 60),
            event=event,
            value=value,
            who=[alert["entity_id"], *alert["others"][:1]],
            test=True,
            only_speakers=only_speakers,
        )

    # -- phones that have a message ---------------------------------------

    @callback
    def remember_mobile(self, alert: dict[str, Any]) -> None:
        """Note which phones got a message, to be able to take it back."""
        record = self.runtime.setdefault(alert["id"], {})
        record["phones"] = sorted(
            {*record.get("phones", []), *alert["mobile"]["targets"]}
        )
        self.save_runtime()

    @callback
    def forget_mobile(self, alert: dict[str, Any]) -> list[str]:
        """Return the phones that got a message, and forget them."""
        return self.runtime.get(alert["id"], {}).pop("phones", [])

    # -- names and habits ---------------------------------------------------

    @property
    def names(self) -> dict[str, str]:
        """Return names approved in any alert about a device, not about a room."""
        return {
            entity_id: name
            for alert in self.alerts.values()
            if not uses_place(alert["template"])
            for entity_id, name in alert["names"].items()
        }

    async def async_look_at_usage(self) -> None:
        """Learn which devices are used; once an hour is enough."""
        now = dt_util.utcnow().timestamp()
        if now - self._looked < 3600:
            return
        self._looked = now
        self.unused = await async_find_unused(self.hass)

    # -- what others need to know -----------------------------------------

    @property
    def language(self) -> str:
        """Return the language of the panel, of pop-ups and of the sentences."""
        return pick_language(self.settings["language"] or self.hass.config.language)

    def voice(self, language: str) -> str | None:
        """Return the text-to-speech entity to use for a language."""
        if self.settings["tts"]:
            return self.settings["tts"]
        voices = sorted(self.hass.states.async_entity_ids("tts"))
        fits = [
            voice
            for voice in voices
            if speaks(voice_languages(self.hass, voice) or [], language)
        ]
        return next(iter(fits or voices), None)

    @callback
    def add_listener(self, listener: Callable[[str | None], None]) -> CALLBACK_TYPE:
        """Call the listener with an alert id, or None when more changed."""
        self._listeners.add(listener)

        @callback
        def remove() -> None:
            self._listeners.discard(listener)

        return remove

    @callback
    def notify_alert(self, alert_id: str | None) -> None:
        """Tell entities and panels that something changed."""
        for listener in list(self._listeners):
            listener(alert_id)
