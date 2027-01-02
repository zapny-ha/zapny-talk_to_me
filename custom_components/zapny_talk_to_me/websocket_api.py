"""How the panel and the pop-ups talk to the integration.

Everyone in the household may switch alerts, try saved ones and close pop-ups.
Only administrators may change or delete anything.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from .catalog import describe_templates, find_devices, find_options, suggest_alert
from .const import DOMAIN, VERSION
from .languages import TOKENS, describe_languages, pick_language
from .manager import Manager
from .models import AlertError, validate_alert
from .templates import TEMPLATES

type Handler = Callable[
    [HomeAssistant, websocket_api.ActiveConnection, dict[str, Any], Manager],
    Awaitable[Any],
]


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register all commands."""
    for command in (
        ws_get,
        ws_subscribe,
        ws_suggest,
        ws_save_alert,
        ws_delete_alert,
        ws_set_enabled,
        ws_test,
        ws_preview,
        ws_save_settings,
        ws_screen,
        ws_set_screen,
        ws_dismiss,
    ):
        websocket_api.async_register_command(hass, command)


def _manager(hass: HomeAssistant) -> Manager | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    return None


def _command(handler: Handler):
    """Find the manager, send the result and turn problems into error codes."""

    @wraps(handler)
    async def wrapper(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        if (manager := _manager(hass)) is None:
            connection.send_error(msg["id"], "not_ready", "Not set up")
            return
        try:
            result = await handler(hass, connection, msg, manager)
        except AlertError as err:
            connection.send_error(msg["id"], err.code, err.code)
        except vol.Invalid as err:
            connection.send_error(msg["id"], "invalid", str(err))
        except KeyError:
            connection.send_error(msg["id"], "not_found", "No such alert")
        else:
            connection.send_result(msg["id"], result)

    return websocket_api.async_response(wrapper)


def _overview(manager: Manager) -> dict[str, Any]:
    return {
        "settings": manager.settings,
        "language": manager.language,
        "automatic": pick_language(manager.hass.config.language),
        "voice": manager.voice(manager.language),
        "screens": manager.describe_screens(),
        "days": manager.days.describe(),
        "alerts": [
            {**alert, "active": manager.is_active(alert["id"])}
            for alert in manager.alerts.values()
        ],
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get"})
@_command
async def ws_get(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Return everything the panel shows."""
    await manager.async_look_at_usage()
    return {
        **_overview(manager),
        "version": VERSION,
        "is_admin": connection.user.is_admin,
        "devices": find_devices(hass, manager.unused),
        "templates": describe_templates(),
        "options": {
            **find_options(hass),
            "languages": describe_languages(),
            "tokens": TOKENS,
        },
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@_command
async def ws_subscribe(hass, connection, msg, manager: Manager) -> None:
    """Send alerts and settings whenever they change."""

    @callback
    def changed(_alert_id: str | None) -> None:
        connection.send_message(
            websocket_api.event_message(msg["id"], _overview(manager))
        )

    @callback
    def stopped() -> None:
        # The panel asks again; the integration may be only reloading.
        connection.send_message(websocket_api.event_message(msg["id"], None))

    remove = manager.add_listener(changed)
    manager.stop_listeners.add(stopped)

    @callback
    def unsubscribe() -> None:
        remove()
        manager.stop_listeners.discard(stopped)

    connection.subscriptions[msg["id"]] = unsubscribe


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/suggest",
        vol.Required("template"): vol.In(tuple(TEMPLATES)),
        vol.Required("entity_id"): str,
        # How the user wants the device to be called.
        vol.Optional("name", default=""): vol.All(str, vol.Strip, vol.Length(max=80)),
    }
)
@_command
async def ws_suggest(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Return a filled-in alert; nothing is saved."""
    return suggest_alert(
        hass,
        msg["template"],
        msg["entity_id"],
        manager.language,
        manager.settings,
        call_it=msg["name"],
        known=manager.names,
        unused=manager.unused,
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/save_alert", vol.Required("alert"): dict}
)
@_command
async def ws_save_alert(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Add or change an alert."""
    return await manager.async_save_alert(msg["alert"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete_alert", vol.Required("alert_id"): str}
)
@_command
async def ws_delete_alert(hass, connection, msg, manager: Manager) -> None:
    """Delete an alert."""
    await manager.async_delete_alert(msg["alert_id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_enabled",
        # None = the main switch.
        vol.Required("alert_id"): vol.Any(None, str),
        vol.Required("enabled"): bool,
    }
)
@_command
async def ws_set_enabled(hass, connection, msg, manager: Manager) -> None:
    """Switch one alert or all of them."""
    await manager.async_set_enabled(msg["alert_id"], msg["enabled"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/test", vol.Required("alert_id"): str}
)
@_command
async def ws_test(hass, connection, msg, manager: Manager) -> None:
    """Try a saved alert."""
    manager.test_alert(manager.alerts[msg["alert_id"]])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/preview",
        vol.Required("alert"): dict,
        vol.Optional("only_speakers", default=False): bool,
    }
)
@_command
async def ws_preview(hass, connection, msg, manager: Manager) -> None:
    """Try an alert that is still being edited."""
    manager.test_alert(validate_alert(msg["alert"]), only_speakers=msg["only_speakers"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/save_settings", vol.Required("settings"): dict}
)
@_command
async def ws_save_settings(hass, connection, msg, manager: Manager) -> None:
    """Change the settings."""
    await manager.async_save_settings(msg["settings"])


_SCREEN_ID = vol.All(str, vol.Match(r"^[a-z0-9]{8,40}$"))


def _hint(connection: websocket_api.ActiveConnection, device: str) -> str:
    """Name a screen until somebody gives it a better name."""
    return f"{device} ({connection.user.name})"[:60] if device else ""


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/screen",
        vol.Optional("screen_id"): _SCREEN_ID,
        vol.Optional("device", default=""): vol.All(str, vol.Length(max=30)),
        # May this screen switch to another view by itself?
        vol.Optional("navigate", default=False): bool,
    }
)
@_command
async def ws_screen(hass, connection, msg, manager: Manager) -> None:
    """Connect a screen that shows pop-ups."""

    @callback
    def send(message: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], message))

    screen_id = msg.get("screen_id")
    remove = manager.announcer.add_screen(send, screen_id)

    @callback
    def changed() -> None:
        if screen_id in manager.screens:
            manager.notify_alert(None)

    @callback
    def unsubscribe() -> None:
        remove()
        changed()

    connection.subscriptions[msg["id"]] = unsubscribe
    if screen_id:
        await manager.async_set_screen(
            screen_id,
            allowed=msg["navigate"],
            hint=_hint(connection, msg["device"]),
        )
        changed()


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_screen",
        vol.Required("screen_id"): _SCREEN_ID,
        vol.Required("navigate"): bool,
        vol.Optional("name", default=""): str,
        vol.Optional("device", default=""): vol.All(str, vol.Length(max=30)),
    }
)
@_command
async def ws_set_screen(hass, connection, msg, manager: Manager) -> None:
    """Change what the screen somebody is using allows, and its name."""
    await manager.async_set_screen(
        msg["screen_id"],
        allowed=msg["navigate"],
        name=msg["name"],
        hint=_hint(connection, msg["device"]),
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/dismiss",
        vol.Required("popup_id"): str,
        vol.Optional("key"): str,
    }
)
@_command
async def ws_dismiss(hass, connection, msg, manager: Manager) -> None:
    """Close a pop-up on all screens."""
    manager.announcer.dismiss_popup(msg["popup_id"], msg.get("key"))
