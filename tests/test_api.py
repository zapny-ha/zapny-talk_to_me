"""The panel, permissions and entities."""

from homeassistant.components import frontend
from homeassistant.config_entries import SOURCE_USER
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.zapny_talk_to_me.const import DOMAIN, STATIC_URL
from custom_components.zapny_talk_to_me.models import AlertError, validate_alert

ALERT = {
    "template": "gate",
    "name": "Brána",
    "entity_id": "cover.gate",
    "sentence": "Brána je otvorená.",
    "speakers": [{"entity_id": "media_player.kitchen"}],
}


async def call(client, command, **data):
    await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **data})
    return await client.receive_json()


@pytest.fixture
async def admin(home, hass_ws_client):
    return await hass_ws_client(home.hass)


@pytest.fixture
async def member(home, hass_ws_client, hass_read_only_access_token):
    """Somebody from the family, without administrator rights."""
    return await hass_ws_client(home.hass, hass_read_only_access_token)


async def test_from_a_suggestion_to_a_running_alert(home, admin):
    result = await call(admin, "suggest", template="gate", entity_id="cover.gate")
    alert = result["result"]["alert"]
    assert alert["enabled"] is False
    alert["speakers"] = ALERT["speakers"]
    alert["enabled"] = True
    alert["delay"] = 0
    saved = (await call(admin, "save_alert", alert=alert))["result"]
    assert saved["enabled"] is False
    home.open()
    await home.settle()
    assert home.said == []
    await call(admin, "set_enabled", alert_id=saved["id"], enabled=True)
    await home.settle()
    assert len(home.said) == 1
    overview = (await call(admin, "get"))["result"]
    assert overview["alerts"][0]["active"] is True
    assert overview["is_admin"] is True


async def test_family_may_switch_and_try_but_not_change(home, admin, member):
    alert_id = await home.add(enabled=False)
    for command, data in (
        ("save_alert", {"alert": ALERT}),
        ("delete_alert", {"alert_id": alert_id}),
        ("save_settings", {"settings": {}}),
        ("preview", {"alert": ALERT}),
        ("suggest", {"template": "gate", "entity_id": "cover.gate"}),
    ):
        answer = await call(member, command, **data)
        assert answer["error"]["code"] == "unauthorized", command
    assert (await call(member, "get"))["result"]["is_admin"] is False
    assert (await call(member, "test", alert_id=alert_id))["success"]
    assert (await call(member, "set_enabled", alert_id=alert_id, enabled=True))[
        "success"
    ]
    assert (await call(member, "set_enabled", alert_id=None, enabled=False))["success"]
    await home.settle()
    assert len(home.said) == 1


async def test_errors_have_codes(home, admin):
    answer = await call(admin, "save_alert", alert={**ALERT, "speakers": []})
    assert answer["error"]["code"] == "no_speaker"
    answer = await call(admin, "save_alert", alert={**ALERT, "sentence": " "})
    assert answer["error"]["code"] == "invalid"
    answer = await call(admin, "test", alert_id="nothing")
    assert answer["error"]["code"] == "not_found"
    await home.hass.config_entries.async_unload(home.entry.entry_id)
    assert (await call(admin, "get"))["error"]["code"] == "not_ready"


async def test_family_screen_gets_popups_and_can_close_them(home, member):
    await home.add(delay=0)
    await member.send_json_auto_id({"type": f"{DOMAIN}/screen"})
    received = [await member.receive_json(), await member.receive_json()]
    assert {item["type"] for item in received} == {"event", "result"}
    home.open()
    await home.settle()
    event = await member.receive_json()
    popup = event["event"]["popups"][0]
    await member.send_json_auto_id(
        {"type": f"{DOMAIN}/dismiss", "popup_id": popup["id"], "key": popup["key"]}
    )
    received = [await member.receive_json(), await member.receive_json()]
    assert [i["event"]["popups"] for i in received if i["type"] == "event"] == [[]]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"navigate": True}, "no_view"),
        ({"mobile": {"enabled": True, "targets": []}}, "no_phone"),
        ({"mode": "silent", "popup": {"enabled": False}}, "nowhere"),
        ({"template": "waste"}, "wrong_device"),
        ({"entity_id": "calendar.waste"}, "wrong_device"),
    ],
)
def test_alert_that_could_never_work(change, code):
    with pytest.raises(AlertError) as err:
        validate_alert({**ALERT, **change})
    assert err.value.code == code


@pytest.mark.parametrize(
    "change",
    [
        {"path": "https://example.com"},
        {"path": "//example.com"},
        {"path": "javascript:alert(1)"},
        {"path": "/\\example.com"},
        {"mobile": {"enabled": True, "targets": ["persistent_notification"]}},
        {"entity_id": "lock.front"},
        {"sound": "../../secret"},
        {"speakers": [{"entity_id": "light.kitchen"}]},
        {"repeat_interval": 0},
        {"something": "else"},
    ],
)
def test_refused(change):
    with pytest.raises(Exception) as err:  # noqa: B017, PT011
        validate_alert({**ALERT, **change})
    assert "Invalid" in type(err.value).__name__ or err.value.code == "wrong_device"


async def test_entities(home):
    hass = home.hass
    registry = er.async_get(hass)
    alert_id = await home.add(enabled=False)
    ids = {
        platform: registry.async_get_entity_id(platform, DOMAIN, f"{alert_id}_{kind}")
        for platform, kind in (
            ("switch", "alert"),
            ("button", "test"),
            ("binary_sensor", "active"),
        )
    }
    assert all(ids.values())
    assert hass.states.get(ids["switch"]).state == "off"
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": ids["switch"]}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": ids["button"]}, blocking=True
    )
    await home.settle()
    assert len(home.said) == 1
    home.open()
    await home.settle()
    assert hass.states.get(ids["binary_sensor"]).state == "on"
    await home.manager.async_delete_alert(alert_id)
    await home.settle()
    assert not any(registry.async_get(item) for item in ids.values())
    assert not any(hass.states.get(item) for item in ids.values())


async def test_renamed_alert_renames_its_switch(home):
    alert_id = await home.add()
    await home.change(alert_id, name="Zadná brána")
    entity_id = er.async_get(home.hass).async_get_entity_id(
        "switch", DOMAIN, f"{alert_id}_alert"
    )
    assert "Zadná brána" in home.hass.states.get(entity_id).name


async def test_incomplete_alert_cannot_be_switched_on(home):
    alert_id = await home.add(enabled=False)
    home.manager.alerts[alert_id] = {**home.manager.alerts[alert_id], "speakers": []}
    entity_id = er.async_get(home.hass).async_get_entity_id(
        "switch", DOMAIN, f"{alert_id}_alert"
    )
    with pytest.raises(HomeAssistantError):
        await home.hass.services.async_call(
            "switch", "turn_on", {"entity_id": entity_id}, blocking=True
        )


async def test_panel_comes_and_goes_with_the_integration(home):
    panels = home.hass.data[frontend.DATA_PANELS]
    assert panels["zapny-talk-to-me"].require_admin is False
    # Added while Home Assistant runs: open pages do not know our own icon yet.
    assert panels["zapny-talk-to-me"].sidebar_icon.startswith("mdi:")
    modules = home.hass.data[frontend.DATA_EXTRA_MODULE_URL]
    assert f"{STATIC_URL}/frontend/screen.js" in modules.urls
    await home.add()
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    await home.settle()
    assert "zapny-talk-to-me" not in panels
    assert f"{STATIC_URL}/frontend/screen.js" not in modules.urls


async def test_removing_deletes_saved_alerts(home, hass_storage):
    await home.add()
    assert f"{DOMAIN}.config" in hass_storage
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    await home.settle()
    assert f"{DOMAIN}.config" not in hass_storage
    assert f"{DOMAIN}.runtime" not in hass_storage


async def test_only_one(home):
    result = await home.hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["reason"] == "single_instance_allowed"


async def test_adding_asks_first(home):
    await home.hass.config_entries.async_remove(home.entry.entry_id)
    result = await home.hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] == "form"


TABLET = "aaaaaaaaaaaa"
OTHER = "bbbbbbbbbbbb"


async def screen(home, client, screen_id, navigate=True):
    """Connect a screen and wait until it is known."""
    await call(
        client, "screen", screen_id=screen_id, device="Android", navigate=navigate
    )
    await home.settle()


async def views(home, client):
    """Return the views a screen was told to open so far."""
    await client.send_json_auto_id({"type": "ping"})
    found = []
    while (message := await client.receive_json())["type"] != "pong":
        if message.get("event", {}).get("type") == "navigate":
            found.append(message["event"]["path"])
    return found


async def test_view_opens_only_on_picked_screens(home, hass_ws_client):
    tablet = await hass_ws_client(home.hass)
    other = await hass_ws_client(home.hass)
    await screen(home, tablet, TABLET)
    await screen(home, other, OTHER)
    await home.add(delay=0, navigate=True, screens=[TABLET])
    home.open()
    await home.settle()
    assert await views(home, tablet) == ["/dom/brana"]
    assert await views(home, other) == []


async def test_view_opens_on_all_screens_when_none_is_picked(home, hass_ws_client):
    tablet = await hass_ws_client(home.hass)
    old = await hass_ws_client(home.hass)
    await screen(home, tablet, TABLET)
    await call(old, "screen")  # A page that was open before the update.
    await home.add(delay=0, navigate=True)
    home.open()
    await home.settle()
    assert await views(home, tablet) == ["/dom/brana"]
    assert await views(home, old) == ["/dom/brana"]


async def test_screens_are_listed_named_and_survive_a_restart(
    home, admin, member, hass_ws_client
):
    tablet = await hass_ws_client(home.hass)
    await screen(home, tablet, TABLET)
    await screen(home, member, OTHER, navigate=False)
    listed = (await call(admin, "get"))["result"]["screens"]
    # A browser that does not allow switching is nobody's business.
    assert [(item["id"], item["active"]) for item in listed] == [(TABLET, True)]
    assert listed[0]["name"].startswith("Android (")

    await call(
        admin, "set_screen", screen_id=TABLET, navigate=True, name=" Tablet chodba "
    )
    await tablet.close()
    await home.settle()
    await home.restart()
    listed = home.manager.describe_screens()
    assert listed == [
        {"id": TABLET, "name": "Tablet chodba", "allowed": True, "active": False}
    ]
    # Connecting again keeps the name.
    again = await hass_ws_client(home.hass)
    await screen(home, again, TABLET)
    assert home.manager.describe_screens()[0]["name"] == "Tablet chodba"
    assert home.manager.describe_screens()[0]["active"] is True


async def test_old_screens_are_forgotten_unless_an_alert_needs_them(home):
    manager = home.manager
    for screen_id in (TABLET, OTHER):
        await manager.async_set_screen(screen_id, allowed=True, name=screen_id)
    await home.add(enabled=False, navigate=True, screens=[TABLET])
    home.freezer.tick(31 * 86400)
    await home.restart()
    assert list(home.manager.screens) == [TABLET]


def test_picking_no_screen_is_refused():
    with pytest.raises(AlertError) as err:
        validate_alert({**ALERT, "navigate": True, "path": "/a", "screens": []})
    assert err.value.code == "no_screen"
