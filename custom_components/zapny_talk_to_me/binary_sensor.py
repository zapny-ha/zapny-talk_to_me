"""Sensors that say whether the problem is there right now."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Add sensors."""
    follow_alerts(entry, async_add_entities, ActiveSensor)


class ActiveSensor(AlertEntity, BinarySensorEntity):
    """On while the watched problem lasts and the alert is switched on."""

    kind = "active"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        """Return whether the problem is there."""
        return self.manager.is_active(self.alert_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return since when, and what is watched."""
        runner = self.manager.runner(self.alert_id)
        since = runner.since if runner and runner.active else None
        return {
            "watched_entity": self.alert["entity_id"],
            "since": since.isoformat() if since else None,
        }
