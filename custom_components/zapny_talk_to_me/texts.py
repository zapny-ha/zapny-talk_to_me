"""Sentences the home can say.

The suggested sentences are only a starting point: the user picks one and edits
it before the alert is switched on. Only values that change are filled in when
the home speaks: how long it lasts and the name of a calendar event.
"""

from __future__ import annotations

import re

from .languages import (
    LANGUAGES,
    PLURALS,
    alert_texts,
    grammar,
    pick_language,
)


def _token(kind: str) -> re.Pattern:
    """Match a value in any language, so that saved alerts always work."""
    words = {data["tokens"][kind] for data in LANGUAGES.values()}
    if kind == "event":
        words.add("udalost")
    return re.compile(
        r"\{\s*(?:" + "|".join(map(re.escape, sorted(words))) + r")\s*\}", re.IGNORECASE
    )


_DURATION = _token("duration")
_LIST = _token("list")
_VALUE = _token("value")
_EVENT = _token("event")

# Words that describe the sensor, not the thing it watches.
_SENSOR_WORDS = re.compile(
    r"\s*[-–(]?\s*\b(?:contact sensor|contact|sensor|state|kontakt|senzor|snímač|stav)\b\)?\s*$",
    re.IGNORECASE,
)


def title(template: str, language: str) -> str:
    """Return the default title of an alert."""
    return alert_texts(template, language)["title"]


def button(template: str, language: str) -> str:
    """Return the default text of the pop-up button."""
    return alert_texts(template, language)["button"]


def uses_place(template: str) -> bool:
    """Is the alert about a room rather than about a device?"""
    return any("{place}" in text for text in alert_texts(template, "en")["sentences"])


def is_named(template: str) -> bool:
    """Does any sentence say the name of the device or of the room?"""
    sentences = alert_texts(template, "en")["sentences"]
    if not sentences:
        return template != "fridge"
    words = ("{name}", "{name_low}", "{place}", "{list}")
    return any(word in text for text in sentences for word in words)


def clean_name(name: str) -> str:
    """Remove trailing words such as "contact sensor" from a device name."""
    cleaned = _SENSOR_WORDS.sub("", name).strip(" -–")
    return cleaned or name.strip()


def _lower_first(text: str) -> str:
    # Keep abbreviations and names like "TV" as they are.
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def _english_fridge(name: str) -> str:
    return "The freezer" if "freezer" in name.lower() else "The fridge"


def _slovak_opening(template: str, name: str) -> tuple[str, str]:
    """Return a name that sounds natural, and which sentences go with it."""
    low = name.lower()
    if template == "fridge":
        return ("Mraznička" if "mraz" in low else "Chladnička"), "one"
    if template == "gate":
        if "vráta" in low:
            return name, "many"
        known = any(word in low for word in ("brán", "gará"))
        return (name if known else f"Brána {name}"), "one"
    if template == "window":
        if "okná" in low:
            return name, "many"
        return (name if "okn" in low else f"Okno {name}"), "neuter"
    return (name if "dver" in low else f"Dvere {name}"), "many"


def suggestions(
    template: str, name: str, language: str, *, area: str = ""
) -> list[str]:
    """Return sentences to choose from, with the device name filled in."""
    lang = pick_language(language)
    name = clean_name(name)
    place = area or name
    sentences = alert_texts(template, lang)["sentences"]
    if not sentences:
        if lang == "sk":
            name, key = _slovak_opening(template, name)
        else:
            name, key = (_english_fridge(name) if template == "fridge" else name), "one"
        sentences = LANGUAGES[lang]["openings"][key]
    if lang == "en" and template not in ("arrived", "fridge"):
        name = name if name.lower().startswith("the ") else f"the {_lower_first(name)}"
    first = name[:1].upper() + name[1:]
    low = name if template == "arrived" else _lower_first(name)
    return [
        sentence.replace("{name_low}", low)
        .replace("{name}", first)
        .replace("{place}", place)
        for sentence in sentences
    ]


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
    rules = grammar(language)
    parts = []
    for count, unit in _split(seconds):
        forms = rules["units"][unit]
        word = forms.get(PLURALS[rules["plural"]](count), forms["other"])
        # Speech engines tend to read "1" and "2" in the wrong gender.
        number = rules["spoken"].get(unit, {}).get(str(count)) if spoken else None
        parts.append(f"{number or count} {word}")
    return rules["and"].join(parts)


def join_names(names: list[str], language: str) -> str:
    """Return "a, b and c", and only the first few of many."""
    rules = grammar(language)
    names = list(dict.fromkeys(names))
    if len(names) > 5:
        more = rules["more"].format(n=len(names) - 4)
        return ", ".join(names[:4]) + more
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + rules["and"] + names[-1]


def format_value(value: float, unit: str, language: str) -> str:
    """Return a measured value, for example "17,5 °C"."""
    text = f"{value:.0f}" if abs(value) >= 100 else f"{round(value, 1):g}"
    return f"{text.replace('.', grammar(language)['decimal'])} {unit}".strip()


def render(
    sentence: str,
    language: str,
    *,
    seconds: float = 0,
    event: str = "",
    names: str = "",
    value: str = "",
    spoken: bool = False,
) -> str:
    """Fill in the values that change."""
    duration = format_duration(seconds, language, spoken=spoken)
    if spoken:
        # Not every voice can read units.
        for unit, words in grammar(language)["measures"].items():
            value = value.replace(unit, words)
    text = _DURATION.sub(lambda _: duration, sentence)
    text = _LIST.sub(lambda _: names, text)
    text = _VALUE.sub(lambda _: value, text)
    return _EVENT.sub(lambda _: event, text).strip()


def example_event(template: str, language: str) -> str:
    """Return an event to try an alert with."""
    return LANGUAGES[pick_language(language)]["examples"][template]
