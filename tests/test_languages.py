"""Every language has everything, and the whole panel uses one."""

import json
from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from custom_components.zapny_talk_to_me import voices
from custom_components.zapny_talk_to_me.catalog import suggest_alert
from custom_components.zapny_talk_to_me.languages import (
    ENGLISH,
    LANGUAGES,
    PLURALS,
    TOKENS,
)
from custom_components.zapny_talk_to_me.texts import format_duration, render

FOLDER = Path(voices.__file__).parent
OTHERS = sorted(set(LANGUAGES) - {"en"})
# Only some languages need these.
OPTIONAL = {"minutes_few", "after_minute", "after_minutes", "after_part"}


def words(text):
    return sorted(re.findall(r"\{(\w+)\}", text))


@pytest.mark.parametrize("language", OTHERS)
def test_panel_is_complete(language):
    panel = LANGUAGES[language]["panel"]
    assert set(panel) - OPTIONAL == set(ENGLISH["panel"])
    for key, text in ENGLISH["panel"].items():
        assert panel[key].strip(), key
        assert words(panel[key]) == words(text), key


@pytest.mark.parametrize("language", OTHERS)
def test_alerts_are_complete(language):
    data = LANGUAGES[language]
    tokens = {word: kind for kind, word in data["tokens"].items()}
    assert set(data["tokens"]) == set(ENGLISH["tokens"])
    assert set(data["alerts"]) == set(ENGLISH["alerts"])
    for template, english in ENGLISH["alerts"].items():
        alert = data["alerts"][template]
        assert alert["title"] and 0 < len(alert["button"]) <= 40
        # Only Slovak builds sentences about doors from the gender of the name.
        assert len(alert["sentences"]) == 4 or (
            not english["sentences"] and "openings" in data
        ), template
        for sentence in alert["sentences"]:
            for word in re.findall(r"\{(\w+)\}", sentence):
                assert word in tokens or word in ("name", "name_low", "place"), sentence


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_grammar_is_complete(language):
    data = LANGUAGES[language]
    grammar = data["grammar"]
    used = {PLURALS[grammar["plural"]](n) for n in range(1, 60)}
    for unit in ("second", "minute", "hour", "day"):
        assert set(grammar["units"][unit]) >= used
    assert set(grammar["measures"]) == set(ENGLISH["grammar"]["measures"])
    assert set(data["examples"]) == {"waste", "event"}
    assert isinstance(data["reviewed"], bool)


@pytest.mark.parametrize("language", sorted(set(OTHERS) - {"sk"}))
def test_names_are_complete(language):
    for group, known in LANGUAGES["sk"]["names"].items():
        assert set(LANGUAGES[language]["names"][group]) == set(known)


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_home_assistant_texts(language):
    def keys(data, path=""):
        if isinstance(data, dict):
            return {key for name in data for key in keys(data[name], f"{path}.{name}")}
        return {(path, *words(data))}

    own, english = (
        json.loads((FOLDER / "translations" / f"{code}.json").read_text())
        for code in (language, "en")
    )
    assert keys(own) == keys(english)


def test_words_for_values_are_not_mixed_up():
    words = [word.lower() for known in TOKENS.values() for word in known]
    assert len(words) == len(set(words))


def test_saved_sentence_works_in_any_language():
    sentence = "Brána je otvorená už {trvanie}."
    assert render(sentence, "en", seconds=120) == "Brána je otvorená už 2 minutes."


async def test_one_setting_for_everything(home):
    alert_id = await home.add(sentence="Brána je otvorená.")
    home.hass.states.async_set("light.a", "on", {"friendly_name": "Lampa"})
    await home.settings(language="en")
    assert home.manager.language == "en"
    found = suggest_alert(
        home.hass, "light", "light.a", home.manager.language, home.manager.settings
    )
    assert found["alert"]["name"] == ENGLISH["alerts"]["light"]["title"]
    assert found["alert"]["language"] == "en"
    # What the user wrote stays.
    assert home.manager.alerts[alert_id]["sentence"] == "Brána je otvorená."


def test_durations_change_with_the_number():
    assert format_duration(300, "sk") == "5 minút"
    assert format_duration(180, "sk") == "3 minúty"


@pytest.fixture
def engines(monkeypatch):
    def engine(default, *supported):
        return SimpleNamespace(default_language=default, supported_languages=supported)

    known = {
        "tts.english": engine("en-US", "en-US", "en-GB"),
        "tts.many": engine("en", "de-AT", "de-DE", "en", "sk_SK"),
        "tts.slovak": engine("sk_SK", "sk_SK"),
    }
    monkeypatch.setattr(voices, "_engine", lambda _hass, name: known.get(name))


def test_voice_is_asked_for_the_right_language(engines):
    assert voices.voice_languages(None, "tts.many") == ["de", "en", "sk"]
    assert voices.voice_languages(None, "tts.unknown") is None
    assert voices.voice_language(None, "tts.many", "sk") == "sk_SK"
    assert voices.voice_language(None, "tts.many", "de") == "de-DE"
    # It speaks it by itself, or not at all.
    assert voices.voice_language(None, "tts.slovak", "sk") is None
    assert voices.voice_language(None, "tts.english", "sk") is None


async def test_saved_alert_keeps_its_language(home):
    alert_id = await home.add(sentence="Brána je otvorená už {trvanie}.")
    assert home.manager.alerts[alert_id]["language"] == "sk"
    # Saved by a version that did not know languages.
    home.manager.alerts[alert_id]["language"] = ""
    await home.settings(language="hu")
    home.open()
    await home.wait(11)
    assert home.said == ["Brána je otvorená už 10 minút."]


async def test_automatic_voice_speaks_the_language(home, engines):
    home.hass.states.async_remove("tts.piper")
    for name in ("tts.english", "tts.slovak"):
        home.hass.states.async_set(name, "unknown")
    assert home.manager.voice("sk") == "tts.slovak"
    assert home.manager.voice("en") == "tts.english"
    await home.settings(tts="tts.english")
    assert home.manager.voice("sk") == "tts.english"
