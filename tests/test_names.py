"""Names the home says and devices it offers."""

import pytest

from custom_components.zapny_talk_to_me.catalog import find_devices, suggest_alert
from custom_components.zapny_talk_to_me.names import translate
from custom_components.zapny_talk_to_me.usage import async_find_unused, judge


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Kitchen Light", "Svetlo v kuchyni"),
        ("Living Room", "Obývačka"),
        ("Front Door", "Vchodové dvere"),
        ("Bathroom Door Sensor", "Dvere do kúpeľne"),
        ("Bedroom Window Left", "Okno vľavo v spálni"),
        ("Corridor Light 2", "Svetlo na chodbe 2"),
        ("Living Room TV", "Televízor v obývačke"),
        ("living_room_blinds", "Žalúzie v obývačke"),
        # Not sure, so nothing is suggested.
        ("Dell-Stano", None),
        ("Tradfri Kitchen Light", None),
        ("Okno spálňa", None),
        ("Kitchen Light Lamp", None),
        ("2", None),
    ],
)
def test_translate(name, expected):
    assert translate(name, "sk") == expected
    assert translate(name, "en") is None


def put(home, entity_id, name, state="off", **attributes):
    home.hass.states.async_set(entity_id, state, {"friendly_name": name, **attributes})


def ids(found, template, group="match"):
    return [item["entity_id"] for item in found[template][group]]


async def test_blinds_are_not_doors(home):
    home.hass.states.async_set("sun.sun", "above_horizon")
    put(home, "cover.a", "Living Room Blind", "open")
    put(home, "cover.b", "Žalúzie spálňa", "open", device_class="door")
    put(home, "cover.c", "Something", "open", current_tilt_position=50)
    put(home, "cover.d", "Roleta", "open", device_class="shutter")
    put(home, "cover.e", "Strange", "open")
    put(home, "binary_sensor.f", "Blind kitchen", device_class="opening")
    put(home, "binary_sensor.g", "Terasové dvere", device_class="door")
    found = find_devices(home.hass)
    assert sorted(ids(found, "blinds")) == ["cover.a", "cover.b", "cover.c", "cover.d"]
    assert ids(found, "blinds", "other") == ["cover.e"]
    assert ids(found, "door") == ["binary_sensor.g"]
    for template in ("gate", "door", "window", "evening", "open_away", "open_rain"):
        assert not {
            "cover.a",
            "cover.b",
            "cover.c",
            "cover.d",
            "binary_sensor.f",
        } & set(ids(found, template)), template


async def test_contact_of_a_blind_is_not_a_door(home):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(home.hass)
    device = dr.async_get(home.hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("test", "1")}, name="XY"
    )
    registry = er.async_get(home.hass)
    for domain in ("cover", "binary_sensor"):
        registry.async_get_or_create(
            domain, "test", domain, suggested_object_id="xy", device_id=device.id
        )
    put(home, "cover.xy", "XY", "open", device_class="blind")
    put(home, "binary_sensor.xy", "XY", device_class="door")
    assert ids(find_devices(home.hass), "door") == []


async def test_browser_screen_is_not_a_light(home):
    from homeassistant.helpers import entity_registry as er

    er.async_get(home.hass).async_get_or_create(
        "light", "browser_mod", "1", suggested_object_id="tablet"
    )
    put(home, "light.tablet", "Tablet", "on")
    put(home, "light.panel", "Panel displej", "on")
    put(home, "light.kitchen", "Kuchyňa", "on")
    found = find_devices(home.hass)
    assert ids(found, "light") == ["light.kitchen"]
    assert ids(found, "light", "other") == ["light.panel"]


async def test_unused_devices_wait_at_the_end(home):
    put(home, "light.a", "A")
    put(home, "light.b", "B")
    put(home, "light.c", "C", "unavailable")
    put(home, "binary_sensor.smoke", "Dym", "unavailable", device_class="smoke")
    found = find_devices(home.hass, {"light.a"})
    assert ids(found, "light") == ["light.b", "light.a", "light.c"]
    assert [item["idle"] for item in found["light"]["match"]] == [False, True, True]
    # A detector is quiet by nature and must never be left out.
    assert found["smoke"]["match"][0]["idle"] is False


def test_judging_the_history():
    day = 86400
    counts = {
        "light.used": (2, 40),
        "light.never": (1, 3),
        "light.gone": (0, 5),
        "light.not_kept": (0, 0),
        "switch.only": (1, 4),
    }
    assert judge(counts, 0, 9 * day) == {"light.never", "light.gone"}
    # A short history says nothing.
    assert judge(counts, 0, 2 * day) == set()
    assert judge(counts, None, 2 * day) == set()


async def test_without_history_nothing_is_unused(home):
    assert await async_find_unused(home.hass) == set()


async def test_suggested_name_is_used_and_remembered(home):
    put(home, "light.k", "Kitchen Light")
    settings = home.manager.settings
    result = suggest_alert(home.hass, "light", "light.k", "sk", settings)
    assert result["alert"]["sentence"].startswith("Svetlo v kuchyni:")
    assert result["names"]["light.k"] == {
        "own": "Kitchen Light",
        "name": "Svetlo v kuchyni",
        "translated": True,
    }
    result = suggest_alert(
        home.hass, "light", "light.k", "sk", settings, call_it="Svetielko"
    )
    assert result["alert"]["sentence"].startswith("Svetielko:")

    await home.add(
        template="light_away",
        entity_id="light.k",
        names={"light.k": "Lustrík", "light.other": "Nič"},
        sentence="{zoznam}",
        enabled=False,
    )
    assert home.manager.names == {"light.k": "Lustrík"}
    home.manager.test_alert(next(iter(home.manager.alerts.values())))
    await home.settle()
    assert home.said == ["Lustrík"]


async def test_blinds_after_dark(home):
    home.hass.states.async_set("sun.sun", "above_horizon")
    put(home, "cover.a", "Žalúzie", "open", device_class="blind")
    await home.add(
        template="blinds", entity_id="cover.a", sentence="{zoznam}", repeat_count=1
    )
    await home.wait(30)
    assert home.said == []
    home.hass.states.async_set("sun.sun", "below_horizon")
    await home.wait(11)
    assert home.said == ["Žalúzie"]
