"""All ready-made alerts: what they watch and how they start.

To add an alert, add a Template here, its sentences in texts.py and its name in
frontend/i18n.js.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import re
from typing import Any
import unicodedata

from homeassistant.core import State

# How an alert decides that it is time.
STATE = "state"  # something lasts for some time
CHECK = "check"  # something is not right at a given time of day
TOMORROW = "tomorrow"  # a calendar has something for tomorrow
TODAY = "today"  # the forecast for today is worth knowing
FINISHED = "finished"  # a machine worked and stopped
MOMENT = "moment"  # something has just happened

GROUPS = ("doors", "safety", "lights", "air", "weather", "people", "care")

UNKNOWN = ("unavailable", "unknown", None)

FRIDGE = re.compile(r"fridge|refrigerat|chladnic|lednic|kuhlschrank")
FREEZER = re.compile(r"freezer|mraznic|mrazak|gefrier")
GATE = re.compile(r"\bgate|garage|\bbran[aykue]?\b|garaz|vrata|\btor\b")
WINDOW = re.compile(r"window|\bokn|fenster")
# Things that cover a window. They open and close, but nobody leaves through them.
SHADE = re.compile(
    r"blind|shutter|roller|\bshades?\b|curtain|awning|louver|drape|jalousie|rollo"
    r"|rolllad|vorhang|zaluzi|rolet|\bzaves(y|u|ov|om)?\b|markiz|tienen|tienidl|screenline"
)
# Lights that are a display or a small lamp of a device.
DISPLAY = re.compile(
    r"screen|display|obrazovk|displej|backlight|podsviet|indicator|indikator"
    r"|status led|led status|led ring"
)
WASTE = re.compile(
    r"waste|trash|garbage|rubbish|\bbins?\b|recycl|smeti|odpad|vyvoz|popeln|mull|abfall"
)
MACHINE = re.compile(
    r"wash|dryer|tumble|dishwash|pracka|pracky|susick|umyvack|waschm|trockner|spulm"
)
OUTSIDE = re.compile(
    r"outdoor|outside|terrace|patio|garden|porch|facade|balcon|driveway"
    r"|vonk|teras|zahrad|balkon|fasad|dvor|exterier|prijazd"
)
FORGET = re.compile(
    r"\biron|hair|curling|heater|stove|oven|kettle|coffee|toaster|solder"
    r"|zehlic|kulm|ohrievac|varic|sporak|rura|kanvic|kavovar|hriankov|spajk"
)
MAIL = re.compile(r"mailbox|letter ?box|post ?box|schranka|briefkasten")
BELL = re.compile(r"doorbell|\bbell\b|zvonc|klingel")
PLANT = re.compile(r"plant|soil|flower|garden|kvet|rastlin|poda|zahrad|pflanz")
CAR = re.compile(r"\bcar\b|vehicle|\bev\b|\bauto\b|tesla|skoda|enyaq|vozidl")
# Temperatures of machines, not of rooms.
NOT_ROOM = re.compile(
    r"cpu|process|chip|board|device temp|battery|bateri|water|voda|vody|boiler|bojler"
    r"|flow|return|spiatock|oven|rura|target|set ?point|dew|rosn|pool|bazen|engine"
    r"|printer|tlaciar|inverter|menic|disk|nas\b|router|heat pump|cerpadl"
)
BIRTHDAY = re.compile(r"birthday|narodenin|menin|geburtstag|family|rodin|holiday|sviat")

IDLE = {
    "off", "idle", "standby", "stand_by", "ready", "finished", "finish", "end", "ended",
    "complete", "completed", "done", "none", "inactive", "stopped", "stop", "power_off",
    "not_running", "programmed", "waiting_to_start",
}  # fmt: skip
WET = {"rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"}
SNOW = {"snowy", "snowy-rainy"}
STORM = {"lightning", "lightning-rainy"}

# Which forecasts a weather entity offers (WeatherEntityFeature).
DAILY = 1
HOURLY = 2


def plain(text: str) -> str:
    """Lower case, without diacritics and underscores."""
    text = unicodedata.normalize("NFKD", text.lower().replace("_", " "))
    return "".join(char for char in text if not unicodedata.combining(char))


def number(state: State, template: str = "") -> float | None:
    """Return the measured value; a weather entity gives the temperature or wind."""
    value = state.state
    if state.domain == "weather" and template == "wind":
        # A gust breaks an awning, not the average.
        value = state.attributes.get("wind_gust_speed")
        if value is None:
            value = state.attributes.get("wind_speed")
    elif state.domain == "weather":
        value = state.attributes.get("temperature")
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if abs(result) < 1e9 else None


def unit_of(state: State, template: str = "") -> str:
    """Return the unit that belongs to number()."""
    attribute = "unit_of_measurement"
    if state.domain == "weather":
        attribute = "wind_speed_unit" if template == "wind" else "temperature_unit"
    return state.attributes.get(attribute) or ""


# -- is there a problem? ------------------------------------------------------


def is_on(state: State) -> bool:
    """Most sensors and switches."""
    return state.state == "on"


def is_open(state: State) -> bool:
    """A cover, a contact or a lock."""
    if state.domain == "cover":
        return state.state != "closed"
    if state.domain == "lock":
        return state.state not in ("locked", "locking")
    return state.state == "on"


def is_playing(state: State) -> bool:
    """A television or a speaker."""
    return state.state in ("on", "playing", "paused", "buffering")


def is_heating_or_cooling(state: State) -> bool:
    """A climate device that is working, or at least switched on."""
    action = state.attributes.get("hvac_action")
    if action is not None:
        return action not in ("off", "idle", "fan")
    return state.state != "off"


def is_rainy(state: State) -> bool:
    """The weather says that it rains."""
    return state.state in WET


def is_error(state: State) -> bool:
    """A vacuum or a mower needs help."""
    return state.state == "error"


def is_disarmed(state: State) -> bool:
    """An alarm that is not armed."""
    return state.state == "disarmed"


def is_home(state: State) -> bool:
    """A person."""
    return state.state == "home"


@dataclass(frozen=True)
class Found:
    """An entity as the rules below see it."""

    state: State
    text: str  # plain name of the entity and of its device
    platform: str = ""
    shade: bool = False  # belongs to a blind or a curtain

    @property
    def domain(self) -> str:
        """Return the domain."""
        return self.state.domain

    @property
    def kind(self) -> str | None:
        """Return the device class."""
        return self.state.attributes.get("device_class")

    def has(self, words: re.Pattern) -> bool:
        """Does the name contain one of the words?"""
        return bool(words.search(self.text))


# -- does this entity suit the alert? True, False = only by hand, None = no ----


def is_shade(item: Found) -> bool:
    """Is it a blind, a shutter or a curtain?"""
    if item.domain == "cover":
        if item.kind in ("blind", "shade", "shutter", "curtain", "awning"):
            return True
        if item.kind in ("gate", "garage"):
            return False
        # Only blinds have slats to tilt.
        if "current_tilt_position" in item.state.attributes:
            return True
        return item.has(SHADE)
    return item.domain == "binary_sensor" and item.has(SHADE)


def _opening(item: Found) -> str | None:
    """Return what kind of opening it is."""
    if item.shade or is_shade(item):
        # A contact with a strange name can still be picked by hand.
        return None if item.domain == "cover" else "other"
    if item.domain == "cover":
        if item.kind not in (None, "gate", "garage", "door"):
            return None
    elif item.domain != "binary_sensor" or item.kind not in (
        "door",
        "garage_door",
        "opening",
        "window",
    ):
        return None
    if item.kind == "window":
        return "window"
    if item.domain != "cover" and (item.has(FRIDGE) or item.has(FREEZER)):
        return "fridge"
    if item.domain != "cover" and item.has(MAIL):
        return "mail"
    if item.kind in ("gate", "garage", "garage_door") or item.has(GATE):
        return "gate"
    if item.has(WINDOW):
        return "window"
    if item.kind in ("door", "opening"):
        return "door"
    return "other"


def _is_opening(kind: str) -> Callable[[Found], bool | None]:
    def find(item: Found) -> bool | None:
        found = _opening(item)
        if found is None or (kind in ("fridge", "mail") and item.domain == "cover"):
            return None
        return found == kind

    return find


def _any_opening(item: Found) -> bool | None:
    found = _opening(item)
    if found is None:
        return True if item.domain == "lock" else None
    return found in ("gate", "door", "window")


def _open_not_lock(item: Found) -> bool | None:
    return None if item.domain == "lock" else _any_opening(item)


def _evening(item: Found) -> bool | None:
    if item.domain == "lock":
        return True
    found = _opening(item)
    return None if found is None else found in ("gate", "door")


def _window(item: Found) -> bool | None:
    found = _opening(item)
    if found is None or item.domain == "cover":
        return None
    return found == "window"


def _blind(item: Found) -> bool | None:
    if item.domain != "cover":
        return None
    if is_shade(item):
        return True
    return False if _opening(item) == "other" else None


def _domain(*domains: str) -> Callable[[Found], bool | None]:
    return lambda item: True if item.domain in domains else None


def _binary(*kinds: str) -> Callable[[Found], bool | None]:
    return lambda item: (
        True if item.domain == "binary_sensor" and item.kind in kinds else None
    )


def _measured(*kinds: str) -> Callable[[Found], bool | None]:
    return lambda item: True if item.domain == "sensor" and item.kind in kinds else None


def _light(item: Found) -> bool | None:
    return not item.has(DISPLAY) if item.domain == "light" else None


def _light_outside(item: Found) -> bool | None:
    if item.domain != "light":
        return None
    return item.has(OUTSIDE) and not item.has(DISPLAY)


def _forgotten(item: Found) -> bool | None:
    if item.domain != "switch":
        return None
    return item.has(FORGET)


def _television(item: Found) -> bool | None:
    if item.domain != "media_player":
        return None
    return item.kind == "tv" or bool(re.search(r"\btv\b|televiz", item.text))


def _machine(item: Found) -> bool | None:
    if item.domain == "sensor":
        if item.kind not in ("power", "enum"):
            return None
        return True if item.has(MACHINE) else (False if item.kind == "power" else None)
    if item.domain == "binary_sensor" and item.kind in ("running", "power"):
        return item.has(MACHINE)
    return None


def _room_temperature(item: Found) -> bool | None:
    if item.domain != "sensor" or item.kind != "temperature":
        return None
    return not any(
        item.has(words) for words in (NOT_ROOM, OUTSIDE, FRIDGE, FREEZER, CAR)
    )


def _room_humidity(item: Found) -> bool | None:
    if item.domain != "sensor" or item.kind != "humidity":
        return None
    return not (item.has(OUTSIDE) or item.has(PLANT))


def _cold_box(words: re.Pattern) -> Callable[[Found], bool | None]:
    def find(item: Found) -> bool | None:
        if item.domain != "sensor" or item.kind != "temperature":
            return None
        return item.has(words)

    return find


def _outside_temperature(item: Found) -> bool | None:
    if item.domain == "weather":
        return True
    if item.domain != "sensor" or item.kind != "temperature":
        return None
    return item.has(OUTSIDE)


def _forecast(item: Found) -> bool | None:
    if item.domain != "weather":
        return None
    features = int(item.state.attributes.get("supported_features") or 0)
    return True if features & (DAILY | HOURLY) else None


def _wind(item: Found) -> bool | None:
    if item.domain == "weather":
        return True if number(item.state, "wind") is not None else None
    return True if item.domain == "sensor" and item.kind == "wind_speed" else None


def _bell(item: Found) -> bool | None:
    if item.domain == "event":
        return True if item.kind == "doorbell" or item.has(BELL) else None
    if item.domain == "binary_sensor" and item.kind in (None, "occupancy", "sound"):
        return True if item.has(BELL) else None
    return None


def _calendar(words: re.Pattern, sensors: bool) -> Callable[[Found], bool | None]:
    def find(item: Found) -> bool | None:
        if item.domain == "calendar":
            return item.has(words)
        # Whether a sensor holds a date is checked by the catalog.
        if sensors and item.domain == "sensor":
            return True if item.has(words) else None
        return None

    return find


def _battery(item: Found) -> bool | None:
    if item.kind != "battery" or item.domain not in ("sensor", "binary_sensor"):
        return None
    if item.platform == "mobile_app":
        return False
    return not re.search(r"phone|telefon|iphone|ipad|tablet|laptop|watch", item.text)


def _important(item: Found) -> bool | None:
    if item.domain in ("lock", "climate", "alarm_control_panel"):
        return True
    if item.domain == "binary_sensor" and item.kind in (
        "door", "garage_door", "opening", "window", "moisture", "smoke", "gas",
        "carbon_monoxide",
    ):  # fmt: skip
        return not item.shade
    return False if item.domain in ("cover", "light", "media_player") else None


def _plant(item: Found) -> bool | None:
    return True if item.domain == "sensor" and item.kind == "moisture" else None


def _car(item: Found) -> bool | None:
    if item.domain != "sensor" or item.kind != "battery":
        return None
    return True if item.has(CAR) else None


@dataclass(frozen=True)
class Template:
    """One ready-made alert."""

    group: str
    find: Callable[[Found], bool | None]
    domains: tuple[str, ...]
    kind: str = STATE
    problem: Callable[[State], bool] = is_on
    # Measured values: which side of the threshold is a problem.
    side: str | None = None
    threshold: float | None = None
    # What else has to be true.
    away: bool = False
    daylight: bool = False
    dark: bool = False
    second: tuple[str, Callable[[State], bool]] | None = None
    # Watch several devices with one alert.
    many: bool = False
    # Speak again when another device joins.
    joins: bool = False
    delay: int = 600
    at: str = "19:00"
    repeat_count: int = 1
    repeat_interval: int = 600
    quiet: str = "default"
    sound: str = "chime"
    icon: str = ""
    values: tuple[str, ...] = field(default=("duration",))

    @property
    def lasts(self) -> bool:
        """Is there something that can be solved, or did it only happen?"""
        return self.kind in (STATE, CHECK, TOMORROW)


OPENINGS = ("binary_sensor", "cover")
SAFETY: dict[str, Any] = {
    "group": "safety",
    "domains": ("binary_sensor",),
    "many": True,
    "joins": True,
    "delay": 0,
    "repeat_count": 10,
    "repeat_interval": 60,
    "quiet": "speak",
    "sound": "urgent",
    "values": ("list",),
}

# Said once in the morning.
DAY: dict[str, Any] = {"at": "07:00", "delay": 0}

# Danger: these never stay silent because of the day.
ALWAYS = ("leak", "smoke", "co", "gas")

TEMPLATES: dict[str, Template] = {
    # Doors and windows
    "gate": Template("doors", _is_opening("gate"), OPENINGS, problem=is_open,
                     repeat_count=3),
    "door": Template("doors", _is_opening("door"), OPENINGS, problem=is_open,
                     delay=300, repeat_count=3),
    "window": Template("doors", _window, OPENINGS, problem=is_open, delay=1800,
                       repeat_count=2, repeat_interval=1800),
    "lock": Template("doors", _domain("lock"), ("lock",), problem=is_open,
                     repeat_count=2),
    "evening": Template("doors", _evening, (*OPENINGS, "lock"), kind=CHECK,
                        problem=is_open, many=True, at="21:30", repeat_count=2,
                        values=("list",), icon="door"),
    "open_away": Template("doors", _any_opening, (*OPENINGS, "lock"), problem=is_open,
                          away=True, many=True, delay=300, repeat_count=2,
                          values=("list", "duration"), icon="door"),
    "open_heating": Template("doors", _window, OPENINGS, problem=is_open, delay=600,
                             second=("climate", is_heating_or_cooling), repeat_count=3,
                             icon="window"),
    "open_rain": Template("doors", _window, OPENINGS, problem=is_open, delay=60,
                          second=("weather", is_rainy), many=True, repeat_count=2,
                          values=("list",), icon="window"),
    "blinds": Template("doors", _blind, ("cover",), problem=is_open, dark=True,
                       many=True, delay=900, values=("list", "duration")),
    # Safety
    "leak": Template(find=_binary("moisture"), **SAFETY),
    "smoke": Template(find=_binary("smoke"), **SAFETY),
    "co": Template(find=_binary("carbon_monoxide"), **SAFETY),
    "gas": Template(find=_binary("gas"), **SAFETY),
    "alarm_away": Template("safety", _domain("alarm_control_panel"),
                           ("alarm_control_panel",), problem=is_disarmed, away=True,
                           delay=300, repeat_count=2),
    # Lights and appliances
    "light": Template("lights", _light, ("light",), delay=7200, repeat_count=2,
                      repeat_interval=3600),
    "light_away": Template("lights", _light, ("light",), away=True, many=True,
                           delay=600, values=("list", "duration"), icon="light"),
    "light_day": Template("lights", _light_outside, ("light",), daylight=True,
                          many=True, delay=1800, values=("list", "duration"),
                          icon="light"),
    "machine": Template("lights", _machine, ("sensor", "binary_sensor"), kind=FINISHED,
                        side="above", threshold=10, delay=180, repeat_count=2,
                        repeat_interval=1800),
    "forgotten": Template("lights", _forgotten, ("switch",), delay=3600,
                          repeat_count=3),
    "tv_away": Template("lights", _television, ("media_player",), problem=is_playing,
                        away=True, many=True, delay=900, values=("list", "duration"),
                        icon="tv"),
    "climate_away": Template("lights", _domain("climate"), ("climate",),
                             problem=is_heating_or_cooling, away=True, many=True,
                             delay=3600, values=("list", "duration"), icon="cold"),
    # Kitchen, air and temperature
    "fridge": Template("air", _is_opening("fridge"), OPENINGS, problem=is_open,
                       delay=120, repeat_count=3),
    "fridge_warm": Template("air", _cold_box(FRIDGE), ("sensor",), side="above",
                            threshold=9, delay=1800, repeat_count=3,
                            repeat_interval=1800, values=("value", "duration"),
                            icon="fridge"),
    "freezer_warm": Template("air", _cold_box(FREEZER), ("sensor",), side="above",
                             threshold=-12, delay=1800, repeat_count=3,
                             repeat_interval=1800, values=("value", "duration"),
                             icon="fridge"),
    "co2": Template("air", _measured("carbon_dioxide"), ("sensor",), side="above",
                    threshold=1200, delay=600, repeat_count=2, repeat_interval=1800,
                    values=("value",), icon="air"),
    "dust": Template("air", _measured("pm25"), ("sensor",), side="above", threshold=35,
                     delay=900, repeat_interval=3600, values=("value",), icon="air"),
    "humid": Template("air", _room_humidity, ("sensor",), side="above", threshold=65,
                      delay=3600, repeat_interval=7200, values=("value", "duration"),
                      icon="drop"),
    "dry": Template("air", _room_humidity, ("sensor",), side="below", threshold=30,
                    delay=3600, repeat_interval=7200, values=("value", "duration"),
                    icon="drop"),
    "cold": Template("air", _room_temperature, ("sensor",), side="below", threshold=17,
                     delay=1800, repeat_interval=7200, values=("value", "duration")),
    "hot": Template("air", _room_temperature, ("sensor",), side="above", threshold=27,
                    delay=1800, repeat_interval=7200, values=("value", "duration")),
    # Weather
    "ice": Template("weather", _outside_temperature, ("weather", "sensor"), kind=TODAY,
                    side="below", threshold=1, values=("value",), icon="cold", **DAY),
    "rain": Template("weather", _forecast, ("weather",), kind=TODAY, icon="rain",
                     **DAY, values=()),
    "snow": Template("weather", _forecast, ("weather",), kind=TODAY, icon="cold",
                     **DAY, values=()),
    "storm": Template("weather", _forecast, ("weather",), kind=TODAY, **DAY, values=()),
    "heat": Template("weather", _forecast, ("weather",), kind=TODAY, side="above",
                     threshold=32, values=("value",), icon="hot", **DAY),
    "wind": Template("weather", _wind, ("weather", "sensor"), side="above",
                     threshold=50, delay=60, repeat_interval=3600, values=("value",),
                     icon="air"),
    "frost": Template("weather", _outside_temperature, ("sensor", "weather"),
                      side="below", threshold=2, delay=600, values=("value",),
                      icon="cold"),
    # People and calendar
    "arrived": Template("people", _domain("person"), ("person",), kind=MOMENT,
                        problem=is_home, delay=0, values=(), icon="person"),
    "bell": Template("people", _bell, ("event", "binary_sensor"), kind=MOMENT, delay=0,
                     values=()),
    "mail": Template("people", _is_opening("mail"), ("binary_sensor",), kind=MOMENT,
                     delay=0, values=()),
    "waste": Template("people", _calendar(WASTE, True), ("calendar", "sensor"),
                      kind=TOMORROW, delay=0, repeat_interval=3600, values=("event",)),
    "event": Template("people", _calendar(BIRTHDAY, False), ("calendar",),
                      kind=TOMORROW, delay=0, repeat_interval=3600, at="18:00",
                      values=("event",)),
    # Looking after things
    "battery": Template("care", _battery, ("sensor", "binary_sensor"), side="below",
                        threshold=15, many=True, joins=True, delay=3600,
                        repeat_interval=86400, values=("list", "value")),
    "offline": Template("care", _important,
                        ("lock", "climate", "alarm_control_panel", "binary_sensor",
                         "cover", "light", "media_player"),
                        many=True, joins=True, delay=3600, repeat_interval=86400,
                        values=("list", "duration")),
    "robot": Template("care", _domain("vacuum", "lawn_mower"),
                      ("vacuum", "lawn_mower"), problem=is_error, delay=60,
                      repeat_count=2, repeat_interval=1800),
    "plant": Template("care", _plant, ("sensor",), side="below", threshold=20,
                      many=True, joins=True, delay=3600, repeat_interval=86400,
                      values=("list", "value")),
    "car": Template("care", _car, ("sensor",), side="above", threshold=80, delay=0,
                    values=("value",)),
}  # fmt: skip

DOMAINS = sorted({domain for item in TEMPLATES.values() for domain in item.domains})


def entity_problem(
    name: str, state: State | None, threshold: float | None, *, was: bool = False
) -> bool | None:
    """Is there a problem with one device? None when the device does not say."""
    template = TEMPLATES[name]
    if name == "offline":
        return state is None or state.state == "unavailable"
    if state is None or state.state in UNKNOWN:
        return None
    if template.side and state.domain != "binary_sensor":
        value = number(state, name)
        if value is None:
            if template.kind == FINISHED:  # A machine that reports its phase in words.
                return state.state.lower() not in IDLE
            return None
        limit = template.threshold if threshold is None else threshold
        # A value that dances around the limit is one event, not twenty.
        slack = max(abs(limit) * 0.03, 0.3) if was else 0
        return (
            value > limit - slack if template.side == "above" else value < limit + slack
        )
    return template.problem(state)
