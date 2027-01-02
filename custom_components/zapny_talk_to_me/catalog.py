"""Find out which alerts make sense in this home.

Everything here is a plain rule over the registries and current states. Nothing
leaves the home and nothing is switched on.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
import re
from typing import Any

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .const import DOMAIN, SOUNDS
from .engine import in_hours, parse_date
from .models import validate_alert
from .names import translate
from .templates import (
    ALWAYS,
    DOMAINS,
    TEMPLATES,
    TODAY,
    TOMORROW,
    Found,
    is_shade,
    plain,
    unit_of,
)
from .texts import button, clean_name, is_named, suggestions, title, uses_place
from .voices import voice_languages

# Entities that only describe a device are worth watching just for these.
DIAGNOSTIC = ("battery",)
# Every browser becomes a light, a player and sensors, none of them a real one.
NOT_DEVICES = ("browser_mod",)
# What people switch; when it is not available, it is probably not in use.
SWITCHED = ("light", "switch", "media_player", "cover")


class _Home:
    """Names and areas of entities."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._entities = er.async_get(hass)
        self._devices = dr.async_get(hass)
        self._areas = ar.async_get(hass)

    def describe(
        self, state: State, *, diagnostic: bool = False
    ) -> dict[str, Any] | None:
        entry = self._entities.async_get(state.entity_id)
        area_id = None
        device_name = ""
        if entry:
            if entry.platform == DOMAIN or entry.hidden_by:
                return None
            if entry.entity_category and not diagnostic:
                return None
            area_id = entry.area_id
            if entry.device_id and (device := self._devices.async_get(entry.device_id)):
                area_id = area_id or device.area_id
                device_name = device.name_by_user or device.name or ""
        area = self._areas.async_get_area(area_id) if area_id else None
        return {
            "entity_id": state.entity_id,
            "name": state.name,
            "area": area.name if area else "",
            "device": entry.device_id if entry else None,
            "_platform": entry.platform if entry else "",
            "unit": state.attributes.get("unit_of_measurement")
            or state.attributes.get("temperature_unit")
            or "",
            "_text": plain(f"{state.name} {device_name} {state.entity_id}"),
        }


def _is_date_sensor(state: State) -> bool:
    if state.attributes.get("device_class") in ("date", "timestamp"):
        return True
    return isinstance(parse_date(state.state), date)


@callback
def find_devices(
    hass: HomeAssistant, unused: set[str] | frozenset[str] = frozenset()
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return devices for every alert: a clear match, and others that could work.

    A device that does not seem to be in use is marked as idle.
    """
    found: dict[str, dict[str, list]] = {
        name: {"match": [], "other": []} for name in TEMPLATES
    }
    home = _Home(hass)

    items: list[tuple[dict[str, Any], Found]] = []
    shades: set[str] = set()
    for state in hass.states.async_all(DOMAINS):
        diagnostic = state.attributes.get("device_class") in DIAGNOSTIC
        if (info := home.describe(state, diagnostic=diagnostic)) is None:
            continue
        item = Found(state, info.pop("_text"), info.pop("_platform"))
        if item.platform in NOT_DEVICES:
            continue
        info["idle"] = (
            state.entity_id in unused
            or bool(state.attributes.get("restored"))
            or (state.domain in SWITCHED and state.state == "unavailable")
        )
        if state.domain == "cover" and info["device"] and is_shade(item):
            shades.add(info["device"])
        items.append((info, item))

    for info, plain_item in items:
        item = replace(plain_item, shade=info["device"] in shades)
        state = item.state
        for name, template in TEMPLATES.items():
            if state.domain not in template.domains:
                continue
            answer = template.find(item)
            if (
                answer
                and template.kind == TOMORROW
                and state.domain == "sensor"
                and not _is_date_sensor(state)
            ):
                continue
            if answer is not None:
                found[name]["match" if answer else "other"].append(
                    {**info, "unit": unit_of(state, name)}
                    if state.domain == "weather"
                    else info
                )

    # Offer only what can really work here.
    for name, template in TEMPLATES.items():
        if (
            (template.away and not hass.states.async_entity_ids("person"))
            or (
                (template.daylight or template.dark)
                and hass.states.get("sun.sun") is None
            )
            or (
                template.second and not hass.states.async_entity_ids(template.second[0])
            )
        ):
            found[name] = {"match": [], "other": []}

    # One device that went away should be reported once, not for all its parts.
    seen: set[str] = set()
    for group in ("match", "other"):
        kept = []
        for info in found["offline"][group]:
            if info["device"] in seen:
                continue
            if info["device"]:
                seen.add(info["device"])
            kept.append(info)
        found["offline"][group] = kept

    for lists in found.values():
        for items in lists.values():
            items.sort(
                key=lambda item: (item["idle"], item["name"].lower(), item["entity_id"])
            )
    return found


@callback
def describe_templates() -> list[dict[str, Any]]:
    """Tell the panel what can be set for each alert."""
    return [
        {
            "id": name,
            "group": item.group,
            "kind": item.kind,
            "many": item.many,
            "second": item.second[0] if item.second else None,
            "side": item.side,
            "threshold": item.threshold,
            "values": item.values,
            "icon": item.icon or name,
            "lasts": item.lasts,
            "named": is_named(name),
            "days": name not in ALWAYS,
        }
        for name, item in TEMPLATES.items()
    ]


@callback
def find_second(hass: HomeAssistant, domain: str, area: str) -> str | None:
    """Return the heating of the same room, or the first one there is."""
    home = _Home(hass)
    infos = [
        info
        for state in hass.states.async_all(domain)
        if (info := home.describe(state))
    ]
    infos.sort(key=lambda info: (not area or info["area"] != area, info["entity_id"]))
    return infos[0]["entity_id"] if infos else None


@callback
def find_options(hass: HomeAssistant) -> dict[str, Any]:
    """Return speakers, voices and phones the user can pick from."""
    home = _Home(hass)
    speakers = []
    for state in hass.states.async_all("media_player"):
        if (info := home.describe(state)) is None:
            continue
        info.pop("_text")
        info.pop("_platform")
        info["available"] = state.state != "unavailable"
        info["can_set_volume"] = bool(
            int(state.attributes.get("supported_features") or 0) & 4
        )
        speakers.append(info)

    phones = []
    for entry in hass.config_entries.async_entries("mobile_app"):
        device_name = entry.data.get("device_name") or entry.title
        service = f"mobile_app_{slugify(device_name)}"
        if hass.services.has_service("notify", service):
            phones.append(
                {
                    "id": service,
                    "name": entry.title or device_name,
                    "system": entry.data.get("os_name") or "",
                }
            )

    return {
        "speakers": sorted(speakers, key=lambda item: item["name"].lower()),
        "voices": [
            {
                "entity_id": state.entity_id,
                "name": state.name,
                "languages": voice_languages(hass, state.entity_id),
            }
            for state in hass.states.async_all("tts")
        ],
        "phones": sorted(phones, key=lambda item: item["name"].lower()),
        "sounds": list(SOUNDS),
        **{
            domain: [
                {"entity_id": state.entity_id, "name": state.name}
                for state in sorted(
                    hass.states.async_all(domain), key=lambda item: item.name.lower()
                )
            ]
            for domain in ("climate", "weather", "calendar")
        },
    }


def _propose(
    template: str, info: dict[str, Any], language: str, known: dict[str, str]
) -> dict[str, Any]:
    """Return how Home Assistant calls a device and how the home could say it."""
    if uses_place(template) and info["area"]:
        own = info["area"]
    else:
        own = clean_name(info["name"])
        if template == "machine":
            own = _MEASURED.sub("", own) or own
        # A name somebody has already approved in another alert.
        if info["entity_id"] in known:
            return {"own": own, "name": known[info["entity_id"]], "translated": False}
    translated = None if template == "arrived" else translate(own, language)
    return {
        "own": own,
        "name": translated or own,
        "translated": translated is not None and translated != own,
    }


# The limit for wind is in km/h.
_KMH = {"m/s": 1 / 3.6, "mph": 0.621371, "kn": 0.539957, "ft/s": 0.911344}

_MEASURED = re.compile(
    r"\s+(current\s+|active\s+|aktuálny\s+)?"
    r"(power|consumption|výkon|spotreba|príkon|state|status|stav)$",
    re.IGNORECASE,
)


@callback
def suggest_alert(
    hass: HomeAssistant,
    template: str,
    entity_id: str,
    language: str,
    settings: dict[str, Any],
    *,
    call_it: str = "",
    known: dict[str, str] | None = None,
    unused: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Return a filled-in alert that is still switched off, and its sentences.

    call_it is a name the user has just typed, known are names from other alerts.
    """
    rules = TEMPLATES[template]
    state = hass.states.get(entity_id)
    info = _Home(hass).describe(state, diagnostic=True) if state else None
    found = find_devices(hass, unused)[template]
    names = {
        item["entity_id"]: _propose(template, item, language, known or {})
        for item in (*found["match"], *found["other"])
    }
    mine = names.get(entity_id)
    name = state.name if state else entity_id
    if template == "machine":
        # "Washer power" is the plug's name, people say just "washer".
        name = _MEASURED.sub("", name) or name
    area = info["area"] if info else ""
    place = area
    if call_it or (mine and mine["name"] != mine["own"]):
        name = place = call_it or mine["name"]
    sentences = suggestions(template, name, language, area=place)

    others = []
    if rules.many:
        others = [
            item["entity_id"]
            for item in found["match"]
            if item["entity_id"] != entity_id and not item["idle"]
        ]
    threshold = rules.threshold
    if state and threshold is not None:
        unit = unit_of(state, template)
        if unit == "°F":
            threshold = round(threshold * 1.8 + 32)
        elif unit in _KMH:
            threshold = round(threshold * _KMH[unit])

    at = rules.at
    if (
        rules.kind == TODAY
        and (quiet := settings["quiet"])["enabled"]
        and in_hours(at, quiet["from"], quiet["to"])
    ):
        # In the morning, but not before the night is over.
        at = quiet["to"]

    alert = {
        "template": template,
        "name": title(template, language),
        "entity_id": entity_id,
        "others": others,
        "second": find_second(hass, rules.second[0], area) if rules.second else None,
        "threshold": threshold,
        "delay": rules.delay,
        "at": at,
        "repeat_count": rules.repeat_count,
        "repeat_interval": rules.repeat_interval,
        "quiet": rules.quiet,
        "sound": rules.sound,
        "language": language,
        "sentence": sentences[0],
        "speakers": settings["speakers"],
        "path": settings["path"],
        "popup": {
            "enabled": True,
            "seconds": settings["popup_seconds"],
            "button": button(template, language),
        },
        "mobile": {"enabled": False, "targets": settings["phones"]},
        # Checked as a silent one, because the user may still have to pick a speaker.
        "mode": "silent",
    }
    alert = validate_alert(alert)
    alert["mode"] = "voice"
    return {"alert": alert, "sentences": sentences, "names": names}
