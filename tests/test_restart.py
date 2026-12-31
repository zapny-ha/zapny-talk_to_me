"""Restarts of Home Assistant and devices that disappear."""

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState


async def test_restart_does_not_repeat_what_was_said(home):
    await home.add(repeat_count=1)
    home.open()
    await home.wait(11)
    await home.restart()
    await home.wait(60)
    assert len(home.said) == 1


async def test_restart_continues_with_the_next_repetition(home):
    await home.add(repeat_count=2)
    home.open()
    await home.wait(11)
    await home.restart()
    assert len(home.said) == 1
    await home.wait(9)
    assert home.said[1:] == ["Brána je otvorená už 20 minút."]


async def test_restart_before_the_first_message(home):
    await home.add(repeat_count=1)
    home.open()
    await home.wait(5)
    await home.restart()
    # After a real restart the state is new, but the gate was open before.
    home.lose()
    home.open()
    await home.wait(5)
    assert home.said == ["Brána je otvorená už 10 minút."]


async def test_closed_while_home_assistant_was_down(home):
    await home.add()
    home.open()
    await home.wait(11)
    await home.hass.config_entries.async_unload(home.entry.entry_id)
    home.close()
    await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.wait(60)
    assert len(home.said) == 1
    assert home.manager.runtime == {}


async def test_silent_until_home_assistant_has_started(home):
    await home.add()
    home.open()
    await home.wait(5)
    await home.hass.config_entries.async_unload(home.entry.entry_id)
    home.hass.set_state(CoreState.starting)
    await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.wait(30)
    assert home.said == []
    home.hass.set_state(CoreState.running)
    home.hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await home.settle()
    assert len(home.said) == 1


async def test_alerts_and_settings_survive(home):
    alert_id = await home.add()
    await home.settings(popup_seconds=30)
    before = home.manager.alerts[alert_id]
    await home.restart()
    assert home.manager.alerts[alert_id] == before
    assert home.manager.settings["popup_seconds"] == 30


async def test_unavailable_is_not_open(home):
    await home.add()
    home.lose()
    await home.wait(60)
    assert home.said == []


async def test_missing_device_does_no_harm(home):
    await home.add(entity_id="cover.gone")
    await home.wait(30)
    assert home.said == []


async def test_short_outage_continues_the_same_event(home):
    await home.add(repeat_count=1)
    home.open()
    await home.wait(6)
    home.lose()
    await home.wait(2)
    home.open()
    await home.wait(2)
    assert home.said == ["Brána je otvorená už 10 minút."]


async def test_flapping_connection_does_not_repeat(home):
    await home.add(repeat_count=1)
    home.open()
    await home.wait(11)
    for _ in range(5):
        home.lose()
        await home.wait(1)
        home.open()
        await home.wait(1)
    assert len(home.said) == 1


async def test_long_outage_starts_over(home):
    await home.add(repeat_count=1)
    home.open()
    await home.wait(8)
    home.lose()
    await home.wait(30)
    home.open()
    await home.wait(9)
    assert home.said == []
    await home.wait(1)
    assert home.said == ["Brána je otvorená už 10 minút."]


async def test_nothing_is_said_while_the_device_is_away(home):
    await home.add()
    home.open()
    await home.wait(11)
    home.lose()
    await home.wait(9)
    assert len(home.said) == 1
