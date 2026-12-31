"""Sentences the home can say.

The suggested sentences are only a starting point: the user picks one and edits
it before the alert is switched on. Only values that change are filled in when
the home speaks: how long it lasts and the name of a calendar event.
"""

from __future__ import annotations

import re

LANGUAGES = ("en", "sk")

_DURATION = re.compile(r"\{\s*(?:duration|trvanie)\s*\}", re.IGNORECASE)
_EVENT = re.compile(r"\{\s*(?:event|udalosť|udalost)\s*\}", re.IGNORECASE)

# (one, two to four, five and more), in the case used after "už".
_SK_UNITS = {
    "second": ("sekundu", "sekundy", "sekúnd"),
    "minute": ("minútu", "minúty", "minút"),
    "hour": ("hodinu", "hodiny", "hodín"),
    "day": ("deň", "dni", "dní"),
}
# Speech engines tend to read "1" and "2" in the wrong gender.
_SK_SPOKEN = {
    "second": {1: "jednu", 2: "dve"},
    "minute": {1: "jednu", 2: "dve"},
    "hour": {1: "jednu", 2: "dve"},
    "day": {1: "jeden", 2: "dva"},
}

_SENTENCES: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "open": (
            "{name} is open.",
            "Heads up, {name} is open.",
            "{name} has been open for {duration}.",
            "{name} is still open. Could someone close it?",
        ),
        "waste": (
            "The bins are collected tomorrow.",
            "Don't forget, the bins are collected tomorrow.",
            "Tomorrow's collection: {event}.",
            "Please take the bins out. They are collected tomorrow.",
        ),
    },
    "sk": {
        "open_one": (
            "{name} je otvorená.",
            "Pozor, {name_low} je otvorená.",
            "{name} je otvorená už {trvanie}.",
            "{name} je stále otvorená. Zavrie ju niekto?",
        ),
        "open_many": (
            "{name} sú otvorené.",
            "Pozor, {name_low} sú otvorené.",
            "{name} sú otvorené už {trvanie}.",
            "{name} sú stále otvorené. Zavrie ich niekto?",
        ),
        "waste": (
            "Zajtra vyvážajú smeti.",
            "Nezabudnite, zajtra vyvážajú smeti.",
            "Zajtra vyvážajú: {udalosť}.",
            "Vyložte, prosím, smeti. Zajtra ich vyvážajú.",
        ),
    },
}

_TITLES = {
    "en": {
        "gate": "Gate left open",
        "door": "Door left open",
        "fridge": "Fridge left open",
        "waste": "Bin collection tomorrow",
    },
    "sk": {
        "gate": "Otvorená brána",
        "door": "Otvorené dvere",
        "fridge": "Otvorená chladnička",
        "waste": "Zajtrajší vývoz smetí",
    },
}

_BUTTONS = {
    "en": {"gate": "Go to the gate", "door": "Go to the door"},
    "sk": {"gate": "Prejsť na bránu", "door": "Prejsť na dvere"},
}
_BUTTON_DEFAULT = {"en": "Show me", "sk": "Zobraziť"}

# Words that describe the sensor, not the thing it watches.
_SENSOR_WORDS = re.compile(
    r"\s*[-–(]?\s*\b(?:contact sensor|contact|sensor|state|kontakt|senzor|snímač|stav)\b\)?\s*$",
    re.IGNORECASE,
)


def pick_language(language: str | None) -> str:
    """Return a supported language for a Home Assistant language code."""
    code = (language or "en").lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else "en"


def title(template: str, language: str) -> str:
    """Return the default title of an alert."""
    return _TITLES[pick_language(language)][template]


def button(template: str, language: str) -> str:
    """Return the default text of the pop-up button."""
    lang = pick_language(language)
    return _BUTTONS[lang].get(template, _BUTTON_DEFAULT[lang])


def clean_name(name: str) -> str:
    """Remove trailing words such as "contact sensor" from a device name."""
    cleaned = _SENSOR_WORDS.sub("", name).strip(" -–")
    return cleaned or name.strip()


def _lower_first(text: str) -> str:
    # Keep abbreviations and names like "TV" as they are.
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def suggestions(template: str, name: str, language: str) -> list[str]:
    """Return sentences to choose from, with the device name filled in."""
    lang = pick_language(language)
    if template == "waste":
        return list(_SENTENCES[lang]["waste"])

    name = clean_name(name)
    if lang == "sk":
        low = name.lower()
        key = "open_one"
        if template == "fridge":
            name = "Chladnička"
        elif template == "gate":
            if "vráta" in low:
                key = "open_many"
            elif not any(word in low for word in ("brán", "gará")):
                name = f"Brána {name}"
        else:
            key = "open_many"
            if "dver" not in low:
                name = f"Dvere {name}"
        name = name[:1].upper() + name[1:]
        low_name = _lower_first(name)
    else:
        key = "open"
        if template == "fridge":
            name = "The fridge"
        elif not name.lower().startswith("the "):
            name = f"The {_lower_first(name)}"
        low_name = _lower_first(name)

    result = []
    for sentence in _SENTENCES[lang][key]:
        spoken = low_name if sentence.startswith("Heads up") else name
        result.append(
            sentence.replace("{name_low}", low_name).replace("{name}", spoken)
        )
    return result


def _split(seconds: float) -> list[tuple[int, str]]:
    seconds = max(1, int(seconds))
    if seconds < 60:
        return [(seconds, "second")]
    minutes = seconds // 60
    if minutes < 60:
        return [(minutes, "minute")]
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        # Nobody needs "7 hours and 13 minutes".
        if hours < 3 and minutes >= 5:
            return [(hours, "hour"), (minutes // 5 * 5, "minute")]
        return [(hours, "hour")]
    return [(hours // 24, "day")]


def format_duration(seconds: float, language: str, *, spoken: bool = False) -> str:
    """Return a duration in natural words, for example "2 minúty"."""
    lang = pick_language(language)
    parts = []
    for count, unit in _split(seconds):
        if lang == "sk":
            forms = _SK_UNITS[unit]
            word = forms[0] if count == 1 else forms[1] if count < 5 else forms[2]
            number = _SK_SPOKEN[unit].get(count, count) if spoken else count
            parts.append(f"{number} {word}")
        else:
            parts.append(f"{count} {unit}{'' if count == 1 else 's'}")
    return (" a " if lang == "sk" else " and ").join(parts)


def render(
    sentence: str,
    language: str,
    *,
    seconds: float = 0,
    event: str = "",
    spoken: bool = False,
) -> str:
    """Fill in the values that change."""
    duration = format_duration(seconds, language, spoken=spoken)
    text = _DURATION.sub(lambda _: duration, sentence)
    return _EVENT.sub(lambda _: event, text).strip()
