"""The other ready-made alerts: what starts them and what ends them."""

import pytest

from .conftest import PHONE

QUIET_OFF = {"enabled": False, "from": "22:00", "to": "06:30", "policy": "morning"}


@pytest.fixture
async def rules(home):
    """A home without quiet hours, and a short way to add an alert."""
    await home.settings(quiet=QUIET_OFF)

    async def add(template, entity_id, sentence="{zoznam}", **changes):
        return await home.add(
            template=template,
            entity_id=entity_id,
            sentence=sentence,
            **{"delay": 0, "repeat_count": 1, **changes},
        )

    home.rule = add
    home.set = home.hass.states.async_set
    return home


async def test_nobody_home(rules):
    rules.set("person.a", "home")
    rules.set("person.b", "not_home")
    rules.set("light.x", "on", {"friendly_name": "Lampa"})
    rules.set("light.y", "off", {"friendly_name": "Stôl"})
    await rules.rule("light_away", "light.x", others=["light.y"], delay=300)
    await rules.wait(20)
    assert rules.said == []
    rules.set("person.a", "Práca")
    await rules.wait(3)
    rules.set("person.a", "home")
    await rules.wait(10)
    assert rules.said == []
    rules.set("person.a", "not_home")
    await rules.wait(6)
    assert rules.said == ["Lampa"]


async def test_nobody_home_is_not_guessed(rules):
    rules.set("light.x", "on")
    await rules.rule("light_away", "light.x")
    rules.set("person.a", "unknown")
    await rules.wait(5)
    assert rules.said == []


async def test_several_devices_are_named_together(rules):
    rules.set("binary_sensor.a", "on", {"friendly_name": "Okno"})
    rules.set("binary_sensor.b", "on", {"friendly_name": "Dvere"})
    rules.set("lock.c", "locked", {"friendly_name": "Zámok"})
    rules.set("person.a", "not_home")
    await rules.rule(
        "open_away", "binary_sensor.a", others=["binary_sensor.b", "lock.c"]
    )
    assert rules.said == ["Okno a Dvere"]


async def test_another_leak_is_said_again(rules):
    rules.set("binary_sensor.a", "on", {"friendly_name": "Práčka"})
    rules.set("binary_sensor.b", "off", {"friendly_name": "Kúpeľňa"})
    await rules.rule("leak", "binary_sensor.a", others=["binary_sensor.b"])
    await rules.wait(5)
    assert rules.said == ["Práčka"]
    rules.set("binary_sensor.b", "on", {"friendly_name": "Kúpeľňa"})
    await rules.settle()
    assert rules.said == ["Práčka", "Práčka a Kúpeľňa"]


async def test_leak_is_not_over_because_the_sensor_went_away(rules):
    rules.set("binary_sensor.a", "on", {"friendly_name": "A"})
    rules.set("binary_sensor.b", "off", {"friendly_name": "B"})
    alert_id = await rules.rule("leak", "binary_sensor.a", others=["binary_sensor.b"])
    rules.set("binary_sensor.a", "unavailable")
    await rules.wait(2)
    assert rules.manager.is_active(alert_id)
    rules.set("binary_sensor.a", "off")
    await rules.settle()
    assert not rules.manager.is_active(alert_id)


async def test_value_dancing_around_the_limit_is_one_event(rules):
    def measure(value):
        rules.set("sensor.co2", str(value), {"unit_of_measurement": "ppm"})

    measure(900)
    await rules.rule("co2", "sensor.co2", "{hodnota}", threshold=1000, delay=300)
    await rules.wait(10)
    for value in (1010, 995, 1005, 990, 1020, 1001):
        measure(value)
        await rules.wait(1)
    assert rules.said == ["1020 ppm"]
    measure(800)
    await rules.settle()
    measure(1100)
    await rules.wait(5)
    assert rules.said == ["1020 ppm", "1100 ppm"]


async def test_unknown_value_is_not_low(rules):
    rules.set("sensor.t", "unknown")
    await rules.rule("cold", "sensor.t", threshold=17)
    rules.set("sensor.t", "nan-ish")
    await rules.wait(5)
    assert rules.said == []


async def test_window_open_while_heating(rules):
    window = {"device_class": "window", "friendly_name": "Okno"}
    rules.set("binary_sensor.w", "on", window)
    rules.set("climate.h", "heat", {"hvac_action": "idle"})
    await rules.rule("open_heating", "binary_sensor.w", second="climate.h", delay=60)
    await rules.wait(5)
    assert rules.said == []
    rules.set("climate.h", "heat", {"hvac_action": "heating"})
    await rules.wait(1)
    assert len(rules.said) == 1


async def test_outdoor_light_only_by_day(rules):
    rules.set("sun.sun", "below_horizon")
    rules.set("light.x", "on")
    await rules.rule("light_day", "light.x", delay=600)
    await rules.wait(30)
    assert rules.said == []
    rules.set("sun.sun", "above_horizon")
    await rules.wait(10)
    assert len(rules.said) == 1


@pytest.mark.parametrize("busy", ["850", "washing"])
async def test_washing_machine(rules, busy):
    idle = "1.5" if busy == "850" else "finished"
    rules.set("sensor.w", idle, {"friendly_name": "Práčka"})
    await rules.rule("machine", "sensor.w", "{zoznam}", delay=180, threshold=10)
    await rules.wait(10)
    assert rules.said == []
    rules.set("sensor.w", busy, {"friendly_name": "Práčka"})
    await rules.wait(20)
    # A pause between two phases, and Home Assistant restarts meanwhile.
    rules.set("sensor.w", idle, {"friendly_name": "Práčka"})
    await rules.wait(2)
    rules.set("sensor.w", busy, {"friendly_name": "Práčka"})
    await rules.wait(5)
    await rules.restart()
    assert rules.said == []
    rules.set("sensor.w", idle, {"friendly_name": "Práčka"})
    await rules.wait(4)
    assert rules.said == ["Práčka"]
    await rules.wait(60)
    assert len(rules.said) == 1
    rules.set("sensor.w", busy, {"friendly_name": "Práčka"})
    await rules.wait(5)
    rules.set("sensor.w", idle, {"friendly_name": "Práčka"})
    await rules.wait(4)
    assert len(rules.said) == 2


async def test_arrival(rules):
    rules.set("person.a", "not_home", {"friendly_name": "Ema"})
    await rules.rule("arrived", "person.a")
    rules.set("person.a", "unavailable")
    rules.set("person.a", "home", {"friendly_name": "Ema"})
    await rules.settle()
    assert rules.said == []
    rules.set("person.a", "not_home", {"friendly_name": "Ema"})
    rules.set("person.a", "home", {"friendly_name": "Ema"})
    await rules.settle()
    assert rules.said == ["Ema"]
    await rules.restart()
    assert len(rules.said) == 1


async def test_doorbell(rules):
    from homeassistant.util import dt as dt_util

    rules.set("event.bell", "unknown")
    await rules.rule("bell", "event.bell", "Niekto zvoní.")
    rules.set("event.bell", dt_util.utcnow().isoformat())
    await rules.settle()
    assert len(rules.said) == 1
    ring = rules.hass.states.get("event.bell").state
    await rules.wait(5)
    # The old ring comes back after a restart.
    rules.set("event.bell", "unavailable")
    rules.set("event.bell", ring)
    await rules.settle()
    assert len(rules.said) == 1
    rules.set("event.bell", dt_util.utcnow().isoformat())
    await rules.settle()
    assert len(rules.said) == 2


async def test_doorbell_at_night_only_reaches_the_phone(rules):
    await rules.settings(quiet={**QUIET_OFF, "enabled": True})
    rules.set("binary_sensor.bell", "off")
    await rules.rule(
        "bell", "binary_sensor.bell", mobile={"enabled": True, "targets": [PHONE]}
    )
    await rules.at("2026-03-10 23:00")
    rules.set("binary_sensor.bell", "on")
    await rules.settle()
    assert rules.said == [] and len(rules.phone) == 1
    await rules.at("2026-03-11 06:30")
    assert rules.said == []


async def test_evening_check(rules):
    rules.set("binary_sensor.d", "on", {"friendly_name": "Dvere"})
    rules.set("lock.l", "locked", {"friendly_name": "Zámok"})
    alert_id = await rules.rule(
        "evening", "binary_sensor.d", others=["lock.l"], at="21:30", repeat_count=2
    )
    await rules.at("2026-03-10 21:29")
    assert rules.said == []
    await rules.at("2026-03-10 21:30")
    assert rules.said == ["Dvere"]
    await rules.restart()
    assert len(rules.said) == 1
    rules.set("binary_sensor.d", "off", {"friendly_name": "Dvere"})
    await rules.settle()
    assert not rules.manager.is_active(alert_id)
    # Somebody goes out later, which is fine.
    rules.set("binary_sensor.d", "on", {"friendly_name": "Dvere"})
    await rules.wait(30)
    assert len(rules.said) == 1
    await rules.at("2026-03-11 00:00")
    await rules.at("2026-03-11 21:30")
    assert len(rules.said) == 2


async def test_evening_check_when_all_is_closed(rules):
    rules.set("lock.l", "locked")
    await rules.rule("evening", "lock.l", at="21:30")
    await rules.at("2026-03-10 21:30")
    rules.set("lock.l", "unlocked")
    await rules.wait(60)
    assert rules.said == []


async def test_device_that_is_not_available(rules):
    rules.set("lock.l", "locked", {"friendly_name": "Zámok"})
    await rules.rule("offline", "lock.l", delay=3600)
    rules.set("lock.l", "unavailable", {"friendly_name": "Zámok"})
    await rules.wait(30)
    rules.set("lock.l", "locked", {"friendly_name": "Zámok"})
    await rules.wait(60)
    assert rules.said == []
    rules.set("lock.l", "unavailable", {"friendly_name": "Zámok"})
    await rules.wait(60)
    assert rules.said == ["Zámok"]


async def test_low_battery_of_both_kinds(rules):
    rules.set("sensor.b", "80", {"device_class": "battery", "friendly_name": "A"})
    rules.set("binary_sensor.b", "on", {"friendly_name": "B"})
    await rules.rule("battery", "sensor.b", others=["binary_sensor.b"], threshold=15)
    assert rules.said == ["B"]
    rules.set("sensor.b", "14", {"device_class": "battery", "friendly_name": "A"})
    await rules.settle()
    assert rules.said == ["B", "A a B"]
