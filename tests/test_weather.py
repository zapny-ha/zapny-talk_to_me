"""Alerts about the weather."""

from datetime import datetime

from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.zapny_talk_to_me.catalog import find_devices, suggest_alert

# The simulated day is Tuesday 10 March 2026, 12:00.

WEATHER = "weather.home"


def hour(time, condition="cloudy", day="2026-03-11", **data):
    return {"datetime": f"{day}T{time}:00+01:00", "condition": condition, **data}


class Sky:
    """A weather entity with a forecast."""

    def __init__(self, home):
        self.home = home
        self.forecast = {"hourly": [], "daily": []}
        self.fails = False
        self.set()

    def set(self, state="cloudy", features=3, **attributes):
        self.home.hass.states.async_set(
            WEATHER,
            state,
            {
                "temperature": 8,
                "temperature_unit": "°C",
                "wind_speed": 10,
                "wind_speed_unit": "km/h",
                "supported_features": features,
                **attributes,
            },
        )

    async def answer(self, call):
        if self.fails:
            raise HomeAssistantError("no internet")
        return {WEATHER: {"forecast": self.forecast[call.data["type"]]}}


@pytest.fixture
async def sky(home):
    sky = Sky(home)
    home.hass.services.async_register(
        "weather", "get_forecasts", sky.answer, supports_response=SupportsResponse.ONLY
    )
    await home.settings(quiet={**home.manager.settings["quiet"], "enabled": False})
    return sky


async def add(home, template, **changes):
    data = {
        "template": template,
        "entity_id": WEATHER,
        "at": "07:00",
        "delay": 0,
        "repeat_count": 1,
        "sentence": "Pozor, {hodnota}.",
    }
    return await home.add(**{**data, **changes})


@pytest.mark.parametrize(
    ("state", "now", "hours", "says"),
    [
        ("cloudy", {"temperature": 0, "humidity": 92}, [], "Pozor, 0 °C."),
        ("sunny", {"temperature": -4, "humidity": 45}, [], None),
        ("cloudy", {"temperature": 6, "humidity": 95}, [], None),
        ("cloudy", {"temperature": -1}, [], "Pozor, -1 °C."),
        ("snowy", {"temperature": 0, "humidity": 50}, [], "Pozor, 0 °C."),
        (
            "cloudy",
            {"temperature": 2, "humidity": 60},
            [hour("08:00", "rainy", temperature=-0.5)],
            "Pozor, -0,5 °C.",
        ),
        # Frost at ten in the evening does not matter in the morning.
        ("rainy", {"temperature": 5}, [hour("22:00", temperature=-3)], None),
    ],
)
async def test_ice(home, sky, state, now, hours, says):
    await add(home, "ice", sentence="Pozor, {hodnota}.")
    sky.set(state, **now)
    sky.forecast["hourly"] = hours or [hour("08:00", temperature=now["temperature"])]
    await home.at("2026-03-11 06:59")
    assert home.said == []
    await home.at("2026-03-11 07:00")
    expected = says and says.replace(" °C", " stupňov")
    assert home.said == ([expected] if expected else [])


async def test_ice_from_a_thermometer(home, sky):
    home.hass.states.async_set(
        "sensor.outside", "-2", {"unit_of_measurement": "°C", "friendly_name": "Vonku"}
    )
    await add(home, "ice", entity_id="sensor.outside")
    await home.at("2026-03-11 07:00")
    assert home.said == ["Pozor, -2 stupňov."]


@pytest.mark.parametrize(
    ("template", "hourly", "daily", "speaks"),
    [
        ("rain", [hour("15:00", "rainy")], [], True),
        ("rain", [hour("15:00", "rainy", precipitation_probability=10)], [], False),
        (
            "rain",
            [hour("15:00", precipitation=1.2, precipitation_probability=70)],
            [],
            True,
        ),
        # It rains late at night, or tomorrow.
        ("rain", [hour("10:00"), hour("23:00", "rainy")], [], False),
        ("rain", [hour("10:00"), hour("10:00", "rainy", "2026-03-12")], [], False),
        ("rain", [], [hour("00:00", "pouring")], True),
        ("rain", [], [hour("00:00", "pouring", "2026-03-12")], False),
        ("snow", [hour("12:00", "snowy")], [], True),
        ("snow", [hour("12:00", "rainy")], [], False),
        ("storm", [hour("17:00", "lightning-rainy")], [], True),
        ("heat", [hour("15:00", temperature=34)], [], True),
        ("heat", [hour("15:00", temperature=31)], [], False),
        ("heat", [], [hour("00:00", "sunny", temperature=35)], True),
    ],
)
async def test_forecast(home, sky, template, hourly, daily, speaks):
    await add(home, template, sentence="Pozor.")
    sky.forecast = {"hourly": hourly, "daily": daily or [hour("00:00")]}
    await home.at("2026-03-11 07:00")
    assert home.said == (["Pozor."] if speaks else [])
    await home.at("2026-03-11 18:00")
    assert len(home.said) == speaks


async def test_heat_says_the_highest_temperature(home, sky):
    await add(home, "heat")
    sky.forecast["daily"] = [hour("00:00", "sunny", temperature=36)]
    await home.at("2026-03-11 07:00")
    assert home.said == ["Pozor, 36 stupňov."]


async def test_no_answer_is_asked_again_but_not_in_the_afternoon(home, sky):
    await add(home, "rain", sentence="Pozor.")
    sky.forecast["hourly"] = [
        hour("15:00", "rainy"),
        hour("15:00", "rainy", "2026-03-12"),
    ]
    sky.fails = True
    await home.at("2026-03-11 07:00")
    assert home.said == []
    sky.fails = False
    await home.wait(6)
    assert home.said == ["Pozor."]
    await home.restart()
    assert len(home.said) == 1

    sky.fails = True
    await home.at("2026-03-12 07:00")
    sky.fails = False
    await home.at("2026-03-12 13:00")
    assert len(home.said) == 1


async def test_setting_up_in_the_morning_says_nothing_yet(home, sky):
    sky.forecast["hourly"] = [hour("15:00", "rainy")]
    await home.at("2026-03-11 07:30")
    await add(home, "rain")
    assert home.said == []


async def test_weather_waits_for_the_end_of_the_night(home, sky):
    await home.settings(
        quiet={"enabled": True, "from": "22:00", "to": "07:30", "policy": "morning"}
    )
    await add(home, "rain", sentence="Pozor.")
    sky.forecast["hourly"] = [hour("15:00", "rainy")]
    await home.at("2026-03-11 07:00")
    assert home.said == []
    await home.at("2026-03-11 07:30")
    assert home.said == ["Pozor."]


async def test_weather_leaves_out_the_weekend(home, sky):
    await add(home, "rain", sentence="Pozor.", skip_days=["weekend"])
    for day in ("13", "14", "15", "16"):  # Friday to Monday
        sky.forecast["hourly"] = [hour("15:00", "rainy", f"2026-03-{day}")]
        await home.at(f"2026-03-{day} 07:00")
    assert len(home.said) == 2


async def test_wind_now(home, sky):
    await add(home, "wind", repeat_interval=3600)
    sky.set(wind_speed=30)
    await home.wait(1)
    assert home.said == []
    sky.set(wind_speed=30, wind_gust_speed=65)
    await home.settle()
    assert home.said == ["Pozor, 65 kilometrov za hodinu."]


async def test_offered_only_with_a_forecast(home, sky):
    found = find_devices(home.hass)
    for template in ("ice", "rain", "snow", "storm", "heat", "wind"):
        assert [i["entity_id"] for i in found[template]["match"]] == [WEATHER]
    assert found["wind"]["match"][0]["unit"] == "km/h"
    assert found["heat"]["match"][0]["unit"] == "°C"
    sky.set(features=0)
    found = find_devices(home.hass)
    assert found["rain"] == {"match": [], "other": []}
    assert found["ice"]["match"]


async def test_suggested_time_and_limits(home, sky):
    settings = home.manager.settings
    settings = {
        **settings,
        "quiet": {**settings["quiet"], "enabled": True, "from": "22:00", "to": "07:30"},
    }
    sky.set(wind_speed_unit="m/s", temperature_unit="°F")

    def suggest(template):
        return suggest_alert(home.hass, template, WEATHER, "sk", settings)["alert"]

    assert suggest("ice")["at"] == "07:30"
    assert suggest("ice")["threshold"] == 34
    assert suggest("wind")["threshold"] == 14
    assert datetime.strptime(suggest("rain")["at"], "%H:%M")
