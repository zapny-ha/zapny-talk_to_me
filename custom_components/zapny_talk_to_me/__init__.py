"""Zapny Talk to Me: the home tells people what they need to know."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    DOMAIN,
    PANEL_ELEMENT,
    PANEL_ICON,
    PANEL_ICON_FALLBACK,
    PANEL_TITLE,
    PANEL_URL_PATH,
    STATIC_URL,
    VERSION,
)
from .manager import Manager
from .websocket_api import async_register_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SWITCH]
FOLDER = Path(__file__).parent
SCREEN_MODULE = f"{STATIC_URL}/frontend/screen.js"

type TalkConfigEntry = ConfigEntry[Manager]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what can be registered only once."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(f"{STATIC_URL}/{name}", str(FOLDER / name), True)
            for name in ("frontend", "languages", "sounds", "brand")
        ]
    )
    async_register_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TalkConfigEntry) -> bool:
    """Start the integration."""
    manager = Manager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager
    just_added = hass.is_running

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON_FALLBACK if just_added else PANEL_ICON,
        module_url=f"{STATIC_URL}/frontend/panel.js",
        config={"version": VERSION, "static": STATIC_URL},
        require_admin=False,
    )
    # Pop-ups have to work on every page of Home Assistant, not only in the panel.
    frontend.add_extra_js_url(hass, SCREEN_MODULE)

    manager.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TalkConfigEntry) -> bool:
    """Stop the integration."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
    frontend.remove_extra_js_url(hass, SCREEN_MODULE)
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: TalkConfigEntry) -> None:
    """Delete saved alerts together with the integration."""
    await Manager(hass, entry).async_remove_data()
