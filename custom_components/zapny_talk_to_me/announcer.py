"""Say it, play it, show it or send it to a phone."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
import logging
from typing import TYPE_CHECKING, Any
import uuid

from homeassistant.components import persistent_notification
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
)
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import DOMAIN, MODE_SILENT, MODE_SOUND, NAME, STATIC_URL
from .templates import TEMPLATES, number, unit_of
from .texts import clean_name, format_value, join_names, render
from .voices import voice_language

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

SUPPORT_VOLUME = 4
SUPPORT_ANNOUNCE = 1048576

START_TIMEOUT = 8
SOUND_SECONDS = 4
CHIME = "lift"
CHIME_SECONDS = 2.5
CALL_TIMEOUT = 30


class Announcer:
    """Deliver announcements to speakers, screens and phones."""

    def __init__(self, hass: HomeAssistant, manager: Manager) -> None:
        """Start with empty screens."""
        self.hass = hass
        self.manager = manager
        self._locks: dict[str, asyncio.Lock] = {}
        self._popups: dict[str, dict[str, Any]] = {}
        self._popup_timers: dict[str, CALLBACK_TYPE] = {}
        # The open pages, and which screen each of them belongs to.
        self._screens: dict[Callable[[dict[str, Any]], None], str | None] = {}

    # -- entry points ------------------------------------------------------

    @callback
    def announce(
        self,
        alert: dict[str, Any],
        *,
        seconds: float,
        event: str = "",
        value: float | None = None,
        who: list[str] | None = None,
        quiet: bool = False,
        navigate: bool = True,
        phones: bool = True,
        test: bool = False,
        only_speakers: bool = False,
    ) -> None:
        """Announce an alert everywhere the user asked for."""
        language = alert["language"] or self.manager.language
        values = {
            "seconds": seconds,
            "event": event,
            "names": self._names(alert, who or [alert["entity_id"]], language),
            "value": self._value(alert, who, value, language),
        }
        text = render(alert["sentence"], language, **values)
        spoken = render(alert["sentence"], language, **values, spoken=True)
        _LOGGER.debug("Announcing %s (quiet: %s)", alert["id"], quiet)

        if alert["mode"] != MODE_SILENT and not quiet:
            self.manager.create_task(self._play_all(alert, spoken, text), "play")
        if only_speakers:
            return
        if not quiet:
            if alert["popup"]["enabled"]:
                seconds = alert["popup"]["seconds"]
                # Nothing would ever end a test that lasts as long as the problem.
                self._show_popup(alert, text, seconds or (30 if test else 0))
            if navigate and alert["navigate"] and alert["path"]:
                wanted = alert["screens"]
                for send, screen_id in list(self._screens.items()):
                    if wanted is None or screen_id in wanted:
                        send({"type": "navigate", "path": alert["path"]})
        if phones and alert["mobile"]["enabled"]:
            if not test:
                self.manager.remember_mobile(alert)
            self.manager.create_task(self._notify_phones(alert, text), "phones")

    def _names(self, alert: dict[str, Any], who: list[str], language: str) -> str:
        states = [self.hass.states.get(entity_id) for entity_id in who]
        return join_names(
            [
                alert["names"].get(entity_id)
                or clean_name(state.name if state else entity_id)
                for state, entity_id in zip(states, who, strict=True)
            ],
            language,
        )

    def _value(
        self,
        alert: dict[str, Any],
        who: list[str] | None,
        value: float | None,
        language: str,
    ) -> str:
        state = self.hass.states.get(who[0] if who else alert["entity_id"])
        if value is None and state:
            value = number(state, alert["template"])
        if value is None:
            return "?"
        unit = unit_of(state, alert["template"]) if state else ""
        return format_value(value, unit, language)

    @callback
    def clear(self, alert: dict[str, Any]) -> None:
        """The problem is gone, so take the messages back."""
        self.dismiss_popup(alert["id"])
        persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{alert['id']}")
        if targets := self.manager.forget_mobile(alert):
            self.manager.create_task(self._clear_phones(alert["id"], targets), "clear")

    @callback
    def stop(self) -> None:
        """Close every pop-up."""
        for popup_id in list(self._popups):
            self.dismiss_popup(popup_id)
        self._send({"type": "stopped"})
        self._screens.clear()

    # -- speakers ----------------------------------------------------------

    async def _play_all(self, alert: dict[str, Any], spoken: str, text: str) -> None:
        results = await asyncio.gather(
            *(self._play(speaker, alert, spoken) for speaker in alert["speakers"])
        )
        if results and not any(results):
            # Nobody heard it, so at least leave a message in Home Assistant.
            persistent_notification.async_create(
                self.hass, text, alert["name"], f"{DOMAIN}_{alert['id']}"
            )

    async def _play(
        self, speaker: dict[str, Any], alert: dict[str, Any], spoken: str
    ) -> bool:
        """Play on one speaker; return whether it worked."""
        entity_id = speaker["entity_id"]
        # Two alerts at once wait for each other instead of talking over.
        async with self._locks.setdefault(entity_id, asyncio.Lock()):
            state = self.hass.states.get(entity_id)
            if state is None or state.state == "unavailable":
                _LOGGER.warning("Speaker %s is not available", entity_id)
                return False
            features = int(state.attributes.get("supported_features") or 0)
            before = state.attributes.get("volume_level")
            volume = speaker["volume"]
            if not features & SUPPORT_VOLUME:
                volume = None
            try:
                if volume is not None:
                    await self._set_volume(entity_id, volume)
                busy = state.state == "playing"
                if alert["mode"] == MODE_SOUND:
                    await self._until_done(
                        entity_id,
                        self._play_sound(entity_id, alert["sound"], features),
                        SOUND_SECONDS,
                        busy,
                    )
                else:
                    if alert["chime"]:
                        await self._until_done(
                            entity_id,
                            self._play_sound(entity_id, CHIME, features),
                            CHIME_SECONDS,
                            busy,
                        )
                    await self._until_done(
                        entity_id,
                        self._speak(
                            entity_id,
                            spoken,
                            alert["language"] or self.manager.language,
                        ),
                        3 + len(spoken) * 0.1,
                        busy,
                    )
            except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
                _LOGGER.warning("Could not play on %s: %s", entity_id, err)
                return False
            finally:
                if volume is not None and before is not None:
                    await self._restore_volume(entity_id, volume, before)
        return True

    async def _until_done(
        self, entity_id: str, play: Coroutine, length: float, busy: bool
    ) -> None:
        """Play and wait until it ends."""
        started = asyncio.Event()
        stopped = asyncio.Event()
        unsub = self._watch(entity_id, started, stopped)
        try:
            await play
            if busy:
                # Music goes on, so the state does not tell when we end.
                await asyncio.sleep(length)
            else:
                await self._wait(started, stopped, length)
        finally:
            unsub()

    def _is_music_assistant(self, entity_id: str) -> bool:
        entry = er.async_get(self.hass).async_get(entity_id)
        return entry is not None and entry.platform == "music_assistant"

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        async with asyncio.timeout(CALL_TIMEOUT):
            await self.hass.services.async_call(domain, service, data, blocking=True)

    async def _speak(self, entity_id: str, message: str, wanted: str) -> None:
        engine = self.manager.voice(wanted)
        if engine is None:
            raise HomeAssistantError("Home Assistant has no text-to-speech voice")
        language = voice_language(self.hass, engine, wanted)
        if self._is_music_assistant(entity_id):
            # Music Assistant rings a bell before every announcement, and
            # tts.speak has no way to ask it not to.
            # Imported here, because a home that only plays sounds may have no voice.
            from homeassistant.components.tts import generate_media_source_id

            await self._call(
                "media_player",
                "play_media",
                {
                    "entity_id": entity_id,
                    "media_content_id": generate_media_source_id(
                        self.hass,
                        message=message,
                        engine=engine,
                        language=language,
                    ),
                    "media_content_type": "music",
                    "announce": True,
                    "extra": {"use_pre_announce": False},
                },
            )
            return
        await self._call(
            "tts",
            "speak",
            {
                "entity_id": engine,
                "media_player_entity_id": entity_id,
                "message": message,
                **({"language": language} if language else {}),
            },
        )

    async def _play_sound(self, entity_id: str, sound: str, features: int) -> None:
        url = f"{STATIC_URL}/sounds/{sound}.mp3"
        try:
            url = f"{get_url(self.hass)}{url}"
        except NoURLAvailableError:
            _LOGGER.debug("No address of Home Assistant is known, trying a path")
        data = {
            "entity_id": entity_id,
            "media_content_id": url,
            "media_content_type": "music",
        }
        if features & SUPPORT_ANNOUNCE:
            data["announce"] = True
        if self._is_music_assistant(entity_id):
            data["extra"] = {"use_pre_announce": False}
        await self._call("media_player", "play_media", data)

    async def _set_volume(self, entity_id: str, volume: float) -> None:
        await self._call(
            "media_player",
            "volume_set",
            {"entity_id": entity_id, "volume_level": volume},
        )

    async def _restore_volume(self, entity_id: str, ours: float, before: float) -> None:
        state = self.hass.states.get(entity_id)
        now = state.attributes.get("volume_level") if state else None
        if now is not None and abs(now - ours) > 0.02:
            return  # Somebody changed it meanwhile; leave it alone.
        try:
            await self._set_volume(entity_id, before)
        except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
            _LOGGER.warning("Could not restore volume of %s: %s", entity_id, err)

    @callback
    def _watch(
        self, entity_id: str, started: asyncio.Event, stopped: asyncio.Event
    ) -> CALLBACK_TYPE:
        @callback
        def changed(event: Any) -> None:
            new = event.data["new_state"]
            if new is None:
                return
            if new.state == "playing":
                started.set()
            elif started.is_set() and new.state != "buffering":
                stopped.set()

        return async_track_state_change_event(self.hass, entity_id, changed)

    @staticmethod
    async def _wait(
        started: asyncio.Event, stopped: asyncio.Event, length: float
    ) -> None:
        """Wait until the speaker is done, or as long as it should take."""
        try:
            async with asyncio.timeout(START_TIMEOUT):
                await started.wait()
        except TimeoutError:
            return
        try:
            async with asyncio.timeout(length):
                await stopped.wait()
        except TimeoutError:
            return

    # -- screens -----------------------------------------------------------

    @callback
    def add_screen(
        self, send: Callable[[dict[str, Any]], None], screen_id: str | None = None
    ) -> CALLBACK_TYPE:
        """Connect a screen and show it what is open now."""
        self._screens[send] = screen_id
        send(self._popup_message())

        @callback
        def remove() -> None:
            self._screens.pop(send, None)

        return remove

    def is_connected(self, screen_id: str) -> bool:
        """Has the screen Home Assistant open right now?"""
        return screen_id in self._screens.values()

    @callback
    def _send(self, message: dict[str, Any]) -> None:
        for send in list(self._screens):
            send(message)

    def _popup_message(self) -> dict[str, Any]:
        now = dt_util.utcnow().timestamp()
        return {
            "type": "popups",
            "popups": [
                {
                    **{key: val for key, val in popup.items() if key != "until"},
                    "remaining": max(0, popup["until"] - now)
                    if popup["until"]
                    else None,
                }
                for popup in self._popups.values()
            ],
        }

    @callback
    def _show_popup(self, alert: dict[str, Any], text: str, seconds: int) -> None:
        popup_id = alert["id"]
        if timer := self._popup_timers.pop(popup_id, None):
            timer()
        self._popups[popup_id] = {
            "id": popup_id,
            "key": uuid.uuid4().hex,
            "icon": TEMPLATES[alert["template"]].icon or alert["template"],
            "text": text,
            "button": alert["popup"]["button"],
            "path": alert["path"],
            "language": self.manager.language,
            "seconds": seconds,
            "until": dt_util.utcnow().timestamp() + seconds if seconds else None,
        }
        if seconds:

            @callback
            def expire(_now: Any) -> None:
                self._popup_timers.pop(popup_id, None)
                self.dismiss_popup(popup_id)

            self._popup_timers[popup_id] = async_call_later(self.hass, seconds, expire)
        self._send(self._popup_message())

    @callback
    def dismiss_popup(self, popup_id: str, key: str | None = None) -> None:
        """Close a pop-up on every screen."""
        popup = self._popups.get(popup_id)
        if popup is None or (key and popup["key"] != key):
            return
        del self._popups[popup_id]
        if timer := self._popup_timers.pop(popup_id, None):
            timer()
        self._send(self._popup_message())

    # -- phones ------------------------------------------------------------

    async def _notify_phones(self, alert: dict[str, Any], text: str) -> None:
        data: dict[str, Any] = {"tag": f"{DOMAIN}_{alert['id']}"}
        if alert["path"]:
            data["url"] = alert["path"]  # iOS
            data["clickAction"] = alert["path"]  # Android
        await asyncio.gather(
            *(
                self._notify(target, {"title": NAME, "message": text, "data": data})
                for target in alert["mobile"]["targets"]
            )
        )

    async def _clear_phones(self, alert_id: str, targets: list[str]) -> None:
        message = {
            "message": "clear_notification",
            "data": {"tag": f"{DOMAIN}_{alert_id}"},
        }
        await asyncio.gather(*(self._notify(target, message) for target in targets))

    async def _notify(self, target: str, data: dict[str, Any]) -> None:
        if not self.hass.services.has_service("notify", target):
            _LOGGER.warning("Phone %s is not available", target)
            return
        try:
            await self._call("notify", target, data)
        except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
            _LOGGER.warning("Could not notify %s: %s", target, err)
