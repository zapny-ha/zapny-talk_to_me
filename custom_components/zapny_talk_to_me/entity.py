"""What the entities of an alert have in common."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, NAME, VERSION
from .manager import Manager


class TalkEntity(Entity):
    """An entity on the only device of the integration."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: Manager) -> None:
        """Keep the manager."""
        self.manager = manager
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manager.entry.entry_id)},
            name=NAME,
            manufacturer="Zapny",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow changes."""
        self.async_on_remove(self.manager.add_listener(self._changed))

    @callback
    def _changed(self, _alert_id: str | None) -> None:
        self.async_write_ha_state()


class AlertEntity(TalkEntity):
    """An entity that belongs to one alert."""

    kind: str

    def __init__(self, manager: Manager, alert_id: str) -> None:
        """Name it after the alert."""
        super().__init__(manager)
        self.alert_id = alert_id
        self._attr_unique_id = f"{alert_id}_{self.kind}"
        self._attr_translation_key = self.kind
        self._attr_translation_placeholders = {"alert": self.alert["name"]}

    @property
    def alert(self) -> dict:
        """Return the alert."""
        return self.manager.alerts[self.alert_id]

    @callback
    def _changed(self, alert_id: str | None) -> None:
        if self.alert_id in self.manager.alerts and alert_id in (None, self.alert_id):
            self.async_write_ha_state()


@callback
def follow_alerts(
    entry: ConfigEntry[Manager],
    async_add_entities: AddEntitiesCallback,
    create: Callable[[Manager, str], AlertEntity],
) -> None:
    """Add an entity for every alert, now and later, and remove it with the alert."""
    manager = entry.runtime_data
    known: dict[str, tuple[str, AlertEntity]] = {}

    @callback
    def add(alert_id: str) -> None:
        entity = create(manager, alert_id)
        known[alert_id] = (manager.alerts[alert_id]["name"], entity)
        async_add_entities([entity])

    async def rename(alert_id: str, old: AlertEntity) -> None:
        # Home Assistant remembers the name of an entity as long as it exists.
        # The registry keeps its id and everything the user changed.
        await old.async_remove()
        if alert_id in manager.alerts:
            add(alert_id)

    @callback
    def update(alert_id: str | None = None) -> None:
        if alert_id is not None:
            return
        registry = er.async_get(manager.hass)
        for gone in known.keys() - manager.alerts.keys():
            _name, entity = known.pop(gone)
            if registry.async_get(entity.entity_id):
                registry.async_remove(entity.entity_id)
        for item, alert in manager.alerts.items():
            if item not in known:
                add(item)
            elif known[item][0] != alert["name"]:
                old = known[item][1]
                known[item] = (alert["name"], old)
                manager.hass.async_create_task(rename(item, old))

    update()
    entry.async_on_unload(manager.add_listener(update))
