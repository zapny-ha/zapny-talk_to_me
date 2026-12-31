"""Switches for one alert and for all of them."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import AlertEntity, TalkEntity, follow_alerts
from .manager import Manager
from .models import AlertError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[Manager],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add switches."""
    async_add_entities([AllAlertsSwitch(entry.runtime_data)])
    follow_alerts(entry, async_add_entities, AlertSwitch)


class AllAlertsSwitch(TalkEntity, SwitchEntity):
    """Switch all alerts at once."""

    _attr_translation_key = "all_alerts"

    def __init__(self, manager: Manager) -> None:
        """Create the switch."""
        super().__init__(manager)
        self._attr_unique_id = f"{manager.entry.entry_id}_all"

    @property
    def is_on(self) -> bool:
        """Return whether the home may speak at all."""
        return self.manager.settings["enabled"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Let the home speak."""
        await self.manager.async_set_enabled(None, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Keep the home silent."""
        await self.manager.async_set_enabled(None, False)


class AlertSwitch(AlertEntity, SwitchEntity):
    """Switch one alert."""

    kind = "alert"

    @property
    def is_on(self) -> bool:
        """Return whether the alert is on."""
        return self.alert["enabled"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the alert on."""
        try:
            await self.manager.async_set_enabled(self.alert_id, True)
        except AlertError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="incomplete_alert"
            ) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the alert off."""
        await self.manager.async_set_enabled(self.alert_id, False)
