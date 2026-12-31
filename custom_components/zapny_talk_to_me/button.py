"""Buttons to try an alert."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AlertEntity, follow_alerts
from .manager import Manager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[Manager],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add buttons."""
    follow_alerts(entry, async_add_entities, TestButton)


class TestButton(AlertEntity, ButtonEntity):
    """Announce the alert now, exactly as it would sound."""

    __test__ = False  # Not a test case, whatever its name suggests.
    kind = "test"

    async def async_press(self) -> None:
        """Announce."""
        self.manager.test_alert(self.alert)
