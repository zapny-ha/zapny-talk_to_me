"""A small simulated home."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.zapny_talk_to_me.const import DOMAIN

SPEAKER = "media_player.kitchen"
PHONE = "mobile_app_phone"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    """Allow the integration to load."""


class Home:
    """Helpers to live a day in the simulated home."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.hass = hass
        self.freezer = freezer
        self.said: list[str] = []
        self.played: list[dict[str, Any]] = []
        self.volumes: list[float] = []
        self.phone: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.calendar_fails = False
        self.entry = MockConfigEntry(domain=DOMAIN, title="Zapny Talk to Me")

    async def prepare(self) -> None:
        hass = self.hass
        await hass.config.async_set_time_zone("Europe/Bratislava")
        hass.config.language = "sk"
        await self.at("2026-03-10 12:00")

        async def speak(call: ServiceCall) -> None:
            self.said.append(call.data["message"])

        async def play(call: ServiceCall) -> None:
            self.played.append(dict(call.data))

        async def volume(call: ServiceCall) -> None:
            self.volumes.append(call.data["volume_level"])
            entity_id = call.data["entity_id"]
            state = hass.states.get(entity_id)
            hass.states.async_set(
                entity_id,
                state.state,
                {**state.attributes, "volume_level": call.data["volume_level"]},
            )

        async def notify(call: ServiceCall) -> None:
            self.phone.append(dict(call.data))

        async def events(call: ServiceCall) -> dict[str, Any]:
            if self.calendar_fails:
                raise_calendar()
            return {call.data["entity_id"]: {"events": self.events}}

        hass.services.async_register("tts", "speak", speak)
        hass.services.async_register("media_player", "play_media", play)
        hass.services.async_register("media_player", "volume_set", volume)
        hass.services.async_register("notify", PHONE, notify)
        hass.services.async_register(
            "calendar", "get_events", events, supports_response=SupportsResponse.ONLY
        )
        hass.states.async_set("tts.piper", "unknown")
        self.set_speaker()
        self.close()
        hass.states.async_set("calendar.waste", "off", {"friendly_name": "Smeti"})

    def set_speaker(self, state: str = "idle", entity_id: str = SPEAKER) -> None:
        self.hass.states.async_set(
            entity_id,
            state,
            {"supported_features": 4 | 1048576, "volume_level": 0.2},
        )

    async def start(self) -> None:
        self.entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.settle()

    async def restart(self, minutes: float = 0) -> None:
        """Unload and load again, as a restart of Home Assistant would."""
        assert await self.hass.config_entries.async_unload(self.entry.entry_id)
        await self.settle()
        if minutes:
            await self.wait(minutes)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.settle()

    @property
    def manager(self):
        return self.entry.runtime_data

    async def settle(self) -> None:
        await self.hass.async_block_till_done(wait_background_tasks=False)
        for _ in range(5):
            await self.hass.async_block_till_done(wait_background_tasks=False)

    async def at(self, local: str) -> None:
        """Move to a local time."""
        moment = datetime.fromisoformat(local).replace(
            tzinfo=dt_util.get_default_time_zone()
        )
        self.freezer.move_to(moment)
        async_fire_time_changed(self.hass, moment)
        await self.settle()

    async def wait(self, minutes: float) -> None:
        """Let time pass minute by minute."""
        for _ in range(max(1, round(minutes))):
            self.freezer.tick(60)
            async_fire_time_changed(self.hass)
            await self.settle()

    def open(self, entity_id: str = "cover.gate") -> None:
        self._set(entity_id, "open" if entity_id.startswith("cover") else "on")

    def close(self, entity_id: str = "cover.gate") -> None:
        self._set(entity_id, "closed" if entity_id.startswith("cover") else "off")

    def lose(self, entity_id: str = "cover.gate") -> None:
        self._set(entity_id, "unavailable")

    def _set(self, entity_id: str, state: str) -> None:
        attributes = {
            "cover.gate": {"device_class": "gate", "friendly_name": "Brána"},
        }.get(entity_id, {"device_class": "door", "friendly_name": entity_id})
        self.hass.states.async_set(entity_id, state, attributes)

    async def add(self, *, enabled: bool = True, **changes: Any) -> str:
        """Add an alert and switch it on."""
        alert = {
            "template": "gate",
            "name": "Otvorená brána",
            "entity_id": "cover.gate",
            "delay": 600,
            "repeat_count": 3,
            "repeat_interval": 600,
            "sentence": "Brána je otvorená už {trvanie}.",
            "speakers": [{"entity_id": SPEAKER, "volume": None}],
            "path": "/dom/brana",
            **changes,
        }
        saved = await self.manager.async_save_alert(alert)
        if enabled:
            await self.manager.async_set_enabled(saved["id"], True)
        await self.settle()
        return saved["id"]

    async def change(self, alert_id: str, **changes: Any) -> None:
        await self.manager.async_save_alert(
            {**self.manager.alerts[alert_id], **changes}
        )
        await self.settle()

    async def settings(self, **changes: Any) -> None:
        await self.manager.async_save_settings({**self.manager.settings, **changes})
        await self.settle()


def raise_calendar() -> None:
    from homeassistant.exceptions import HomeAssistantError

    raise HomeAssistantError("calendar is offline")


@pytest.fixture(autouse=True)
def _fast_speakers(monkeypatch):
    """Do not wait for speakers that play nothing."""
    from custom_components.zapny_talk_to_me import announcer

    monkeypatch.setattr(announcer, "START_TIMEOUT", 0)


@pytest.fixture
async def home(hass, freezer, hass_storage, monkeypatch) -> Home:
    """Return a running home without alerts."""
    from homeassistant.components import frontend

    # The real frontend package is not needed to register a panel.
    monkeypatch.setattr(
        frontend, "_frontend_root", lambda _path: __import__("pathlib").Path("/tmp")
    )
    home = Home(hass, freezer)
    await home.prepare()
    assert await async_setup_component(hass, "http", {})
    await home.start()
    return home
