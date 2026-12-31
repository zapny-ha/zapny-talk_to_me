"""Quiet hours, by default 22:00 to 06:30."""

import pytest

from .conftest import PHONE


async def test_says_it_once_in_the_morning(home):
    await home.add()
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(60)
    assert home.said == []
    await home.at("2026-03-11 06:29")
    assert home.said == []
    await home.at("2026-03-11 06:30")
    assert home.said == ["Brána je otvorená už 7 hodín."]
    await home.wait(120)
    assert len(home.said) == 1


async def test_closed_during_the_night_means_no_morning_message(home):
    await home.add()
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(60)
    home.close()
    await home.at("2026-03-11 06:30")
    assert home.said == []


async def test_mute_forgets_it(home):
    await home.add(quiet="mute")
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(60)
    await home.at("2026-03-11 06:30")
    await home.wait(60)
    assert home.said == []


async def test_important_alert_speaks_at_night(home):
    await home.add(quiet="speak", repeat_count=1)
    await home.at("2026-03-11 02:00")
    home.open()
    await home.wait(10)
    assert len(home.said) == 1


async def test_quiet_begins_between_repetitions(home):
    await home.add(quiet="mute")
    await home.at("2026-03-10 21:35")
    home.open()
    await home.wait(60)
    # 21:45 and 21:55 are heard, 22:05 is not.
    assert len(home.said) == 2


@pytest.mark.parametrize(("clock", "count"), [("21:50", 0), ("21:49", 1)])
async def test_exact_beginning(home, clock, count):
    await home.add(quiet="mute", repeat_count=1)
    await home.at(f"2026-03-10 {clock}")
    home.open()
    await home.wait(10)
    assert len(home.said) == count


async def test_switched_off_quiet_hours(home):
    await home.settings(quiet={**home.manager.settings["quiet"], "enabled": False})
    await home.add(repeat_count=1)
    await home.at("2026-03-11 02:00")
    home.open()
    await home.wait(10)
    assert len(home.said) == 1


async def test_phone_gets_it_at_night_but_not_again_in_the_morning(home):
    await home.add(repeat_count=1, mobile={"enabled": True, "targets": [PHONE]})
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(10)
    assert home.said == []
    assert len(home.phone) == 1
    await home.at("2026-03-11 06:30")
    assert len(home.said) == 1
    assert len(home.phone) == 1


async def test_restart_during_the_night_keeps_the_morning_message(home):
    await home.add()
    await home.at("2026-03-10 23:00")
    home.open()
    await home.wait(40)
    await home.restart()
    await home.at("2026-03-11 06:30")
    assert home.said == ["Brána je otvorená už 7 hodín."]


async def test_short_night_when_the_clock_changes(home):
    """On 29 March 2026 the night is an hour shorter."""
    await home.add()
    await home.at("2026-03-28 23:00")
    home.open()
    await home.wait(40)
    await home.at("2026-03-29 06:29")
    assert home.said == []
    await home.at("2026-03-29 06:30")
    assert home.said == ["Brána je otvorená už 6 hodín."]
