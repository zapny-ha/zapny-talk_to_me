"""Find out which alerts make sense in this home.

Everything here is a plain rule over the registries and current states. Nothing
leaves the home and nothing is switched on.
"""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any
import unicodedata

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import DOMAIN, SOUNDS
from .models import TEMPLATES, validate_alert
from .texts import button, clean_name, suggestions, title

FRIDGE = re.compile(r"fridge|refrigerat|freezer|chladnic|mraznic|lednic|kuhlschrank")
GATE = re.compile(r"\bgate|garage|\bbran[aykue]?\b|garaz|vrata|\btor\b")
WINDOW = re.compile(r"window|\bokn|fenster")
WASTE = re.compile(
    r"waste|trash|garbage|rubbish|\bbins?\b|recycl|smeti|odpad|vyvoz|popeln|mull|abfall"
)

DEFAULT_DELAY = {"gate": 600, "door": 300, "fridge": 120, "waste": 0}


def plain(text: str) -> str:
    """Lower case, without diacritics and underscores."""
    text = unicodedata.normalize("NFKD", text.lower().replace("_", " "))
    return "".join(char for char in text if not unicodedata.combining(char))


def parse_date(value: str) -> date | None:
    """Return the local date of a sensor state."""
    if parsed := dt_util.parse_datetime(value):
        return dt_util.as_local(parsed).date() if parsed.tzinfo else parsed.date()
    return dt_util.parse_date(value)


class _Home:
    """Names and areas of entities."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._entities = er.async_get(hass)
        self._devices = dr.async_get(hass)
        self._areas = ar.async_get(hass)

    def describe(self, state: State) -> dict[str, Any] | None:
        entry = self._entities.async_get(state.entity_id)
        area_id = None
        device_name = ""
        if entry:
            if entry.platform == DOMAIN or entry.hidden_by or entry.entity_category:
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
            "_text": plain(f"{state.name} {device_name} {state.entity_id}"),
        }


def _is_date_sensor(state: State) -> bool:
    if state.attributes.get("device_class") in ("date", "timestamp"):
        return True
    return isinstance(parse_date(state.state), date | datetime)


@callback
def find_devices(hass: HomeAssistant) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return devices for every alert: a clear match, and others that could work."""
    found: dict[str, dict[str, list]] = {
        template: {"match": [], "other": []} for template in TEMPLATES
    }
    home = _Home(hass)

    for state in hass.states.async_all(("binary_sensor", "cover")):
        device_class = state.attributes.get("device_class")
        is_cover = state.domain == "cover"
        if is_cover:
            if device_class not in (None, "gate", "garage", "door"):
                continue
        elif device_class not in ("door", "garage_door", "opening"):
            continue
        if (info := home.describe(state)) is None:
            continue
        text = info.pop("_text")

        if not is_cover and FRIDGE.search(text):
            kind = "fridge"
        elif device_class in ("gate", "garage", "garage_door") or GATE.search(text):
            kind = "gate"
        elif device_class == "door" or (
            device_class == "opening" and not WINDOW.search(text)
        ):
            kind = "door"
        else:
            kind = None
        for template in ("gate", "door", "fridge"):
            if template == "fridge" and is_cover:
                continue
            found[template]["match" if template == kind else "other"].append(info)

    for state in hass.states.async_all(("calendar", "sensor")):
        if state.domain == "sensor":
            if state.state in ("unknown", "unavailable"):
                if state.attributes.get("device_class") not in ("date", "timestamp"):
                    continue
            elif not _is_date_sensor(state):
                continue
        if (info := home.describe(state)) is None:
            continue
        text = info.pop("_text")
        if WASTE.search(text):
            found["waste"]["match"].append(info)
        elif state.domain == "calendar":
            found["waste"]["other"].append(info)

    for lists in found.values():
        for items in lists.values():
            items.sort(key=lambda item: (item["name"].lower(), item["entity_id"]))
    return found


@callback
def find_options(hass: HomeAssistant) -> dict[str, Any]:
    """Return speakers, voices and phones the user can pick from."""
    home = _Home(hass)
    speakers = []
    for state in hass.states.async_all("media_player"):
        if (info := home.describe(state)) is None:
            continue
        info.pop("_text")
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
            {"entity_id": state.entity_id, "name": state.name}
            for state in hass.states.async_all("tts")
        ],
        "phones": sorted(phones, key=lambda item: item["name"].lower()),
        "sounds": list(SOUNDS),
    }


@callback
def suggest_alert(
    hass: HomeAssistant,
    template: str,
    entity_id: str,
    language: str,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Return a filled-in alert that is still switched off, and its sentences."""
    state = hass.states.get(entity_id)
    name = state.name if state else entity_id
    sentences = suggestions(template, name, language)
    silent = not settings["speakers"]
    alert = {
        "template": template,
        "name": title(template, language),
        "entity_id": entity_id,
        "delay": DEFAULT_DELAY[template],
        "repeat_count": 1 if template == "waste" else 3,
        "repeat_interval": 3600 if template == "waste" else 600,
        "mode": "silent" if silent else "voice",
        "sentence": sentences[0 if template == "waste" else 2],
        "speakers": settings["speakers"],
        "path": settings["path"],
        "popup": {
            "enabled": True,
            "seconds": settings["popup_seconds"],
            "button": button(template, language),
        },
        "mobile": {"enabled": False, "targets": settings["phones"]},
    }
    alert = validate_alert(alert)
    # Without a default speaker the user still starts with the voice and picks one.
    alert["mode"] = "voice"
    return {"alert": alert, "sentences": sentences, "device": clean_name(name)}
