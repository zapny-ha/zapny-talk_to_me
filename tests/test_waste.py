"""Tomorrow's bin collection."""

import pytest

PLASTIC = {"start": "2026-03-11", "end": "2026-03-12", "summary": "Plasty"}


async def add(home, **changes):
    return await home.add(
        template="waste",
        name="Smeti",
        entity_id=changes.pop("entity_id", "calendar.waste"),
        at="19:00",
        repeat_count=changes.pop("repeat_count", 1),
        repeat_interval=3600,
        sentence="Zajtra vyvážajú: {udalosť}.",
        **changes,
    )


async def test_reminds_the_evening_before(home):
    home.events = [PLASTIC]
    await add(home)
    await home.at("2026-03-10 18:59")
    assert home.said == []
    await home.at("2026-03-10 19:00")
    assert home.said == ["Zajtra vyvážajú: Plasty."]
    await home.wait(60)
    assert len(home.said) == 1


async def test_silent_when_nothing_is_collected(home):
    await add(home)
    await home.at("2026-03-10 19:00")
    await home.wait(60)
    assert home.said == []


async def test_works_again_the_next_day(home):
    home.events = [PLASTIC]
    await add(home)
    await home.at("2026-03-10 19:00")
    home.events = [{"start": "2026-03-12", "end": "2026-03-13", "summary": "Papier"}]
    await home.at("2026-03-11 00:00")
    await home.at("2026-03-11 19:00")
    assert home.said == ["Zajtra vyvážajú: Plasty.", "Zajtra vyvážajú: Papier."]


async def test_timed_event_and_running_event(home):
    home.events = [
        {"start": "2026-03-11T06:00:00+01:00", "end": "x", "summary": "Sklo"},
        {"start": "2026-03-09", "end": "2026-03-20", "summary": "Prázdniny"},
    ]
    await add(home)
    await home.at("2026-03-10 19:00")
    assert home.said == ["Zajtra vyvážajú: Sklo."]


@pytest.mark.parametrize(
    ("words", "expected"),
    [("plast, sklo", ["Zajtra vyvážajú: Plasty."]), ("papier", [])],
)
async def test_only_matching_events(home, words, expected):
    home.events = [
        PLASTIC,
        {"start": "2026-03-11", "end": "2026-03-12", "summary": "Zubár"},
    ]
    await add(home, filter=words)
    await home.at("2026-03-10 19:00")
    assert home.said == expected


async def test_repeats_but_not_after_midnight(home):
    home.events = [PLASTIC]
    await home.settings(quiet={**home.manager.settings["quiet"], "enabled": False})
    await add(home, repeat_count=20)
    await home.at("2026-03-10 19:00")
    await home.wait(5 * 60 + 30)
    assert len(home.said) == 5  # 19, 20, 21, 22 and 23 o'clock


async def test_never_says_tomorrow_in_the_morning(home):
    home.events = [PLASTIC]
    await home.settings(quiet={**home.manager.settings["quiet"], "from": "18:00"})
    await add(home)
    await home.at("2026-03-10 19:00")
    await home.at("2026-03-11 00:00")
    await home.at("2026-03-11 06:30")
    assert home.said == []


async def test_restart_in_the_evening(home):
    home.events = [PLASTIC]
    await add(home)
    await home.at("2026-03-10 19:00")
    await home.restart(minutes=10)
    assert len(home.said) == 1


async def test_home_assistant_was_down_at_the_time(home):
    home.events = [PLASTIC]
    await add(home)
    await home.hass.config_entries.async_unload(home.entry.entry_id)
    await home.at("2026-03-10 20:15")
    await home.hass.config_entries.async_setup(home.entry.entry_id)
    await home.settle()
    assert len(home.said) == 1


async def test_setting_it_up_later_does_not_shout_at_once(home):
    home.events = [PLASTIC]
    await home.at("2026-03-10 20:00")
    await add(home)
    await home.wait(60)
    assert home.said == []


async def test_calendar_offline_is_asked_again(home):
    home.events = [PLASTIC]
    home.calendar_fails = True
    await add(home)
    await home.at("2026-03-10 19:00")
    assert home.said == []
    home.calendar_fails = False
    await home.wait(5)
    assert len(home.said) == 1


async def test_sensor_with_a_date(home):
    home.hass.states.async_set(
        "sensor.plasty",
        "2026-03-11",
        {"device_class": "date", "friendly_name": "Plasty"},
    )
    await add(home, entity_id="sensor.plasty")
    await home.at("2026-03-10 19:00")
    assert home.said == ["Zajtra vyvážajú: Plasty."]
