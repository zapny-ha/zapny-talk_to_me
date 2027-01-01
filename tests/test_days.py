"""Weekends, public holidays and school breaks."""

from datetime import date

import pytest

from custom_components.zapny_talk_to_me.days import _event_days, count_days
from custom_components.zapny_talk_to_me.models import validate_alert

# The simulated day is Tuesday 10 March 2026.


def test_slovak_days():
    """Compared with the dates published by the ministry for 2027."""
    found = count_days("SK", "ZI", "sk", (2027,))
    holidays = found["holiday"]
    assert date(2027, 5, 8) in holidays
    assert date(2027, 9, 15) in holidays
    # Since 2024 and 2025 these are ordinary working days.
    assert date(2027, 9, 1) not in holidays
    assert date(2027, 11, 17) not in holidays
    school = found["school"]
    assert date(2027, 2, 1) in school
    assert date(2027, 2, 15) in school
    assert date(2027, 3, 1) not in school
    assert date(2027, 3, 1) in count_days("SK", "BL", "sk", (2027,))["school"]
    assert date(2027, 2, 22) in count_days("SK", "KI", "sk", (2027,))["school"]
    assert {"id": "ZI", "name": "Žilinský kraj"} in found["regions"]


def test_without_a_region_only_common_breaks_count():
    school = count_days("SK", "", "sk", (2027,))["school"]
    assert date(2027, 7, 15) in school
    assert not {date(2027, 2, 15), date(2027, 2, 22), date(2027, 3, 1)} & set(school)


def test_country_without_data():
    assert count_days("", "", "sk", (2027,))["holiday"] == {}
    czech = count_days("CZ", "", "sk", (2027,))
    assert czech["holiday"] and not czech["school"]


async def test_days_of_an_event(home):
    assert _event_days({"start": "2026-02-16", "end": "2026-02-18"}) == [
        date(2026, 2, 16),
        date(2026, 2, 17),
    ]
    assert _event_days(
        {"start": "2026-02-16T08:00:00+01:00", "end": "2026-02-17T00:00:00+01:00"}
    ) == [date(2026, 2, 16)]


@pytest.fixture
async def slovak(home):
    home.hass.config.country = "SK"
    await home.manager.async_refresh_days()
    return home


async def test_silent_over_the_weekend_then_speaks(slovak):
    home = slovak
    await home.at("2026-03-13 23:50")
    await home.settings(quiet={"enabled": False})
    await home.add(skip_days=["weekend"], repeat_count=1, delay=900)
    home.open()
    await home.settle()
    await home.wait(60)
    assert home.said == []
    await home.at("2026-03-15 23:58")
    assert home.said == []
    await home.at("2026-03-16 00:00")
    assert len(home.said) == 1


async def test_window_and_a_holiday_together(slovak):
    home = slovak
    # Good Friday to Easter Monday.
    await home.at("2026-04-03 07:00")
    await home.add(
        skip_days=["weekend", "holiday"],
        window={"from": "08:00", "to": "20:00"},
        repeat_count=1,
        delay=0,
    )
    home.open()
    await home.settle()
    for day in ("03", "04", "05", "06"):
        await home.at(f"2026-04-{day} 12:00")
        assert home.said == []
    await home.at("2026-04-07 07:59")
    assert home.said == []
    await home.at("2026-04-07 08:00")
    assert len(home.said) == 1


async def test_night_message_does_not_catch_up_on_a_day_off(slovak):
    home = slovak
    await home.at("2026-03-13 22:30")
    await home.add(skip_days=["weekend"], repeat_count=1, delay=0, quiet="morning")
    home.open()
    await home.settle()
    await home.at("2026-03-14 06:30")
    await home.at("2026-03-15 06:30")
    assert home.said == []
    await home.at("2026-03-16 06:30")
    assert len(home.said) == 1


async def test_evening_check_is_left_out(slovak):
    home = slovak
    home.open()
    await home.add(template="evening", at="21:00", skip_days=["school"])
    await home.at("2026-07-10 21:00")
    await home.at("2026-07-10 21:30")
    assert home.said == []
    await home.at("2026-09-02 12:00")
    await home.at("2026-09-02 21:00")
    assert len(home.said) == 1


async def test_own_calendar_for_breaks(home):
    home.events = [{"start": "2026-03-10", "end": "2026-03-11", "summary": "Voľno"}]
    await home.add(skip_days=["school"], repeat_count=1, delay=0)
    home.open()
    await home.settle()
    assert len(home.said) == 1
    await home.settings(days={"school_calendar": "calendar.waste"})
    described = home.manager.days.describe()["school"]
    assert described["next"]["name"] == "Voľno"
    assert described["problem"] is None
    home.close()
    await home.settle()
    home.open()
    await home.settle()
    assert len(home.said) == 1

    # A calendar that stops answering does not forget what it said.
    home.calendar_fails = True
    await home.manager.async_refresh_days()
    assert home.manager.days.found["school"]
    assert home.manager.days.describe()["school"]["problem"] == "calendar_failed"


async def test_problems_are_named(home):
    home.hass.config.country = None
    await home.manager.async_refresh_days()
    assert home.manager.days.describe()["holiday"]["problem"] == "no_country"
    await home.settings(days={"country": "CZ"})
    described = home.manager.days.describe()
    assert described["holiday"]["problem"] is None
    assert described["school"]["problem"] == "no_dates"
    await home.settings(days={"country": "SK"})
    assert home.manager.days.describe()["school"]["problem"] == "no_region"
    await home.settings(days={"country": "SK", "region": "ZI"})
    assert home.manager.days.describe()["school"]["problem"] is None


async def test_unknown_dates_mean_an_ordinary_day(home, monkeypatch):
    from custom_components.zapny_talk_to_me import days

    def broken(*_args):
        raise RuntimeError("a new library")

    monkeypatch.setattr(days, "count_days", broken)
    await home.manager.async_refresh_days()
    await home.add(skip_days=["holiday", "school"], repeat_count=1, delay=0)
    home.open()
    await home.settle()
    assert len(home.said) == 1


def test_danger_does_not_wait_for_monday():
    alert = {
        "template": "leak",
        "name": "Voda",
        "entity_id": "binary_sensor.water",
        "sentence": "Voda!",
        "mode": "silent",
        "skip_days": ["weekend", "holiday"],
    }
    assert validate_alert(alert)["skip_days"] == []
