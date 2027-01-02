"""Suggest how the home should call a device.

Devices often have English names and the home speaks another language. A small dictionary
covers usual names. When any word is not in it, nothing is suggested, because a
half-translated name is worse than the original. Names in Home Assistant are
never changed, and the user sees every suggestion before it is used.
"""

from __future__ import annotations

import re

from .languages import LANGUAGES
from .templates import plain

_SILENT = {"the", "sensor", "contact", "smart", "state", "my", "detector", "switch"}


def _table(source: dict) -> dict[str, object]:
    return {
        phrase: value
        for phrases, value in source.items()
        for phrase in phrases.split("|")
    }


def _known(names: dict[str, dict]) -> dict[str, tuple[str, object]]:
    return {
        phrase: (kind, value)
        for kind, group in (
            ("place", "places"),
            ("thing", "things"),
            ("detail", "details"),
        )
        for phrase, value in _table(names[group]).items()
    }


# Places are written as: how it is called, where something is, where a door leads.
_NAMES = {
    code: _known(data["names"]) for code, data in LANGUAGES.items() if "names" in data
}
_LONGEST = max(len(phrase.split()) for known in _NAMES.values() for phrase in known)


def translate(name: str, language: str) -> str | None:
    """Return the name for a usual English one, or None when not sure."""
    if (known_names := _NAMES.get(language)) is None:
        return None
    words = re.findall(r"[a-z]+|\d+", plain(name).replace("'", ""))
    found: dict[str, list] = {"place": [], "thing": [], "detail": [], "number": []}
    at = 0
    while at < len(words):
        for length in range(min(_LONGEST, len(words) - at), 0, -1):
            if known := known_names.get(" ".join(words[at : at + length])):
                found[known[0]].append(known[1])
                at += length
                break
        else:
            if words[at].isdigit():
                found["number"].append(words[at])
            elif words[at] not in _SILENT:
                return None
            at += 1
    places, things = found["place"], found["thing"]
    if len(things) > 1 or len(places) > 2 or not (things or places):
        return None
    if things:
        doors = things[0] == known_names["door"][1]
        parts = [
            things[0],
            *found["detail"],
            *(
                place[2 if doors and index == 0 else 1]
                for index, place in enumerate(places)
            ),
        ]
    else:
        parts = [places[0][0], *(place[1] for place in places[1:]), *found["detail"]]
    return " ".join([*parts, *found["number"]])
