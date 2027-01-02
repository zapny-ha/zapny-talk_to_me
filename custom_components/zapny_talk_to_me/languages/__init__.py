"""Everything that is different in each language.

One JSON file is one language: texts of the panel, ready-made alerts with their
sentences, a small grammar and usual names of devices. English is the original;
what a file does not have is taken from it. The panel reads the same files.

To add a language, copy en.json, translate the values and keep {words in braces}.
Set "reviewed" to true only when a native speaker has checked it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# The modules of an integration are imported outside of the event loop.
LANGUAGES: dict[str, dict[str, Any]] = {
    file.stem: json.loads(file.read_text(encoding="utf-8"))
    for file in sorted(Path(__file__).parent.glob("*.json"))
}
ENGLISH = LANGUAGES["en"]

# How each language writes the values that change, such as {duration}.
TOKENS: dict[str, list[str]] = {
    kind: sorted({data["tokens"][kind] for data in LANGUAGES.values()})
    for kind in ENGLISH["tokens"]
}


def _slavic(n: int) -> str:
    return "one" if n == 1 else "few" if 2 <= n <= 4 else "other"


def _polish(n: int) -> str:
    if n == 1:
        return "one"
    return "few" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "other"


# How words change after a number.
PLURALS = {
    "none": lambda n: "other",
    "two": lambda n: "one" if n == 1 else "other",
    "slavic": _slavic,
    "polish": _polish,
}


def pick_language(language: str | None) -> str:
    """Return a supported language for a Home Assistant language code."""
    code = (language or "en").lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else "en"


def grammar(language: str) -> dict[str, Any]:
    """Return rules for numbers and lists."""
    return LANGUAGES[pick_language(language)]["grammar"]


def alert_texts(template: str, language: str) -> dict[str, Any]:
    """Return the title, the button and the sentences of an alert."""
    own = LANGUAGES[pick_language(language)].get("alerts", {}).get(template, {})
    return {**ENGLISH["alerts"][template], **own}


def describe_languages() -> list[dict[str, Any]]:
    """Tell the panel what can be picked."""
    return sorted(
        (
            {"id": code, "name": data["name"], "reviewed": data["reviewed"]}
            for code, data in LANGUAGES.items()
        ),
        key=lambda item: item["name"].lower(),
    )
