"""Which languages a text-to-speech voice can speak."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant


def _base(language: str) -> str:
    code = language.lower().replace("_", "-").split("-")[0]
    return "no" if code == "nb" else code


def _engine(hass: HomeAssistant, entity_id: str) -> Any:
    if "tts" not in hass.config.components:
        return None
    # Imported here, because a home that only plays sounds may have no voice.
    from homeassistant.components.tts import DATA_COMPONENT

    component = hass.data.get(DATA_COMPONENT)
    return component.get_entity(entity_id) if component else None


def speaks(languages: list[str], language: str) -> bool:
    """Is the language among the codes from voice_languages()?"""
    return _base(language) in languages


def voice_languages(hass: HomeAssistant, entity_id: str) -> list[str] | None:
    """Return short codes such as "sk", or None when it is not known."""
    if (engine := _engine(hass, entity_id)) is None:
        return None
    return sorted({_base(item) for item in engine.supported_languages or ()}) or None


def voice_language(hass: HomeAssistant, entity_id: str, language: str) -> str | None:
    """Return the language to ask for, or None to leave it to the voice."""
    if (engine := _engine(hass, entity_id)) is None:
        return None
    if _base(engine.default_language or "") == _base(language):
        return None
    fits = [
        item
        for item in engine.supported_languages or ()
        if _base(item) == _base(language)
    ]
    # "de-DE" rather than "de-AT".
    usual = (
        language,
        f"{language}-{language.upper()}",
        f"{language}_{language.upper()}",
    )
    return next((item for item in usual if item in fits), fits[0] if fits else None)
