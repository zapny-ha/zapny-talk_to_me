"""What an alert and the settings look like, and how they are checked."""

from __future__ import annotations

import re
from typing import Any
import uuid

import voluptuous as vol

from .const import (
    MODE_SILENT,
    MODE_SOUND,
    MODE_VOICE,
    QUIET_DEFAULT,
    QUIET_MORNING,
    QUIET_MUTE,
    QUIET_SPEAK,
    SOUNDS,
)
from .days import HOLIDAY, KINDS, SCHOOL
from .languages import LANGUAGES
from .templates import ALWAYS, CHECK, DOMAINS, TEMPLATES

_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_SCREEN = re.compile(r"^[a-z0-9]{8,40}$")
_PHONE = re.compile(r"^mobile_app_[a-z0-9_]+$")


def _time(value: Any) -> str:
    if not isinstance(value, str) or not _TIME.match(value):
        raise vol.Invalid("expected a time such as 19:00")
    return value


def _entity(*domains: str):
    def check(value: Any) -> str:
        if not isinstance(value, str) or not _ENTITY.match(value):
            raise vol.Invalid("expected an entity")
        if value.split(".", 1)[0] not in domains:
            raise vol.Invalid(f"expected an entity from {', '.join(domains)}")
        return value

    return check


def _phone(value: Any) -> str:
    # Only phones: this must never become a way to call any notify action.
    if not isinstance(value, str) or not _PHONE.match(value):
        raise vol.Invalid("expected a phone with the Home Assistant app")
    return value


def _screen(value: Any) -> str:
    if not isinstance(value, str) or not _SCREEN.match(value):
        raise vol.Invalid("expected a screen")
    return value


def _path(value: Any) -> str:
    """Accept only a path inside this Home Assistant."""
    if not isinstance(value, str):
        raise vol.Invalid("expected a path")
    value = value.strip()
    if value and (
        not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(char) < 32 for char in value)
    ):
        raise vol.Invalid("expected a path such as /lovelace/gate")
    return value


def _text(limit: int):
    return vol.All(str, vol.Strip, vol.Length(max=limit))


_VOLUME = vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=1)))

SPEAKER_SCHEMA = vol.Schema(
    {
        vol.Required("entity_id"): _entity("media_player"),
        vol.Optional("volume", default=None): _VOLUME,
    }
)

ALERT_SCHEMA = vol.Schema(
    {
        vol.Optional("id", default=lambda: uuid.uuid4().hex): vol.Match(
            r"^[a-z0-9]{8,40}$"
        ),
        vol.Required("template"): vol.In(tuple(TEMPLATES)),
        vol.Required("name"): vol.All(_text(80), vol.Length(min=1)),
        vol.Optional("enabled", default=False): bool,
        vol.Required("entity_id"): _entity(*DOMAINS),
        # More devices of the same kind, and a second condition such as the heating.
        vol.Optional("others", default=list): vol.All(
            [_entity(*DOMAINS)], vol.Length(max=300)
        ),
        vol.Optional("second", default=None): vol.Any(
            None, _entity("climate", "weather")
        ),
        # How the home says the name, when not as Home Assistant does.
        vol.Optional("names", default=dict): vol.All(
            {_entity(*DOMAINS): vol.All(_text(80), vol.Length(min=1))},
            vol.Length(max=301),
        ),
        # None = the usual value of the alert.
        vol.Optional("threshold", default=None): vol.Any(
            None, vol.All(vol.Coerce(float), vol.Range(min=-1000, max=1000000))
        ),
        # Watching a state: how long it has to last.
        vol.Optional("delay", default=600): vol.All(int, vol.Range(min=0, max=86400)),
        # Waste collection: when to remind, and which calendar events count.
        vol.Optional("at", default="19:00"): _time,
        vol.Optional("filter", default=""): _text(120),
        vol.Optional("window", default=None): vol.Any(
            None, vol.Schema({vol.Required("from"): _time, vol.Required("to"): _time})
        ),
        # Days when the alert stays silent.
        vol.Optional("skip_days", default=list): [vol.In(KINDS)],
        vol.Optional("repeat_count", default=1): vol.All(int, vol.Range(min=1, max=20)),
        vol.Optional("repeat_interval", default=600): vol.All(
            int, vol.Range(min=60, max=86400)
        ),
        vol.Optional("mode", default=MODE_VOICE): vol.In(
            (MODE_VOICE, MODE_SOUND, MODE_SILENT)
        ),
        vol.Optional("sound", default="chime"): vol.In(SOUNDS),
        # A short tone before the sentence.
        vol.Optional("chime", default=False): bool,
        # It stays when the language of the panel changes. Empty = the same one.
        vol.Optional("language", default=""): vol.In(("", *LANGUAGES)),
        vol.Required("sentence"): vol.All(_text(300), vol.Length(min=1)),
        vol.Optional("speakers", default=list): vol.All(
            [SPEAKER_SCHEMA], vol.Length(max=20)
        ),
        vol.Optional("quiet", default=QUIET_DEFAULT): vol.In(
            (QUIET_DEFAULT, QUIET_MUTE, QUIET_MORNING, QUIET_SPEAK)
        ),
        # Where the pop-up button, the phone notification and the screen lead.
        vol.Optional("path", default=""): _path,
        vol.Optional("popup", default=dict): vol.Schema(
            {
                vol.Optional("enabled", default=True): bool,
                # 0 = as long as the problem lasts.
                vol.Optional("seconds", default=120): vol.All(
                    int, vol.Range(min=0, max=86400)
                ),
                vol.Optional("button", default=""): _text(40),
            }
        ),
        vol.Optional("navigate", default=False): bool,
        # None = every screen where it is allowed.
        vol.Optional("screens", default=None): vol.Any(
            None, vol.All([_screen], vol.Length(max=50))
        ),
        vol.Optional("mobile", default=dict): vol.Schema(
            {
                vol.Optional("enabled", default=False): bool,
                vol.Optional("targets", default=list): vol.All(
                    [_phone], vol.Length(max=20)
                ),
            }
        ),
    }
)

# A screen that may switch views by itself, for example a tablet on the wall.
SCREEN_SCHEMA = vol.Schema(
    {
        vol.Required("id"): _screen,
        vol.Required("name"): vol.All(_text(60), vol.Length(min=1)),
        vol.Required("allowed"): bool,
        vol.Required("seen"): vol.Coerce(float),
    }
)

SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional("enabled", default=True): bool,
        vol.Optional("language", default=""): vol.In(("", *LANGUAGES)),
        vol.Optional("tts", default=""): vol.Any("", _entity("tts")),
        vol.Optional("speakers", default=list): vol.All(
            [SPEAKER_SCHEMA], vol.Length(max=20)
        ),
        vol.Optional("quiet", default=dict): vol.Schema(
            {
                vol.Optional("enabled", default=True): bool,
                vol.Optional("from", default="22:00"): _time,
                vol.Optional("to", default="06:30"): _time,
                vol.Optional("policy", default=QUIET_MORNING): vol.In(
                    (QUIET_MUTE, QUIET_MORNING)
                ),
            }
        ),
        vol.Optional("days", default=dict): vol.Schema(
            {
                # "" = as in Home Assistant
                vol.Optional("country", default=""): vol.Match(r"^([A-Z]{2})?$"),
                vol.Optional("region", default=""): _text(40),
                # "" = dates the integration knows
                vol.Optional(f"{HOLIDAY}_calendar", default=""): vol.Any(
                    "", _entity("calendar")
                ),
                vol.Optional(f"{SCHOOL}_calendar", default=""): vol.Any(
                    "", _entity("calendar")
                ),
            }
        ),
        vol.Optional("popup_seconds", default=120): vol.All(
            int, vol.Range(min=0, max=86400)
        ),
        vol.Optional("path", default=""): _path,
        vol.Optional("phones", default=list): vol.All([_phone], vol.Length(max=20)),
    }
)


class AlertError(Exception):
    """The alert cannot work as it is; the code is translated in the panel."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


def validate_alert(data: dict[str, Any]) -> dict[str, Any]:
    """Return a complete alert, or raise when it could never reach anyone."""
    alert = ALERT_SCHEMA(data)
    template = TEMPLATES[alert["template"]]
    alert["others"] = [
        item for item in dict.fromkeys(alert["others"]) if item != alert["entity_id"]
    ]
    alert["names"] = {
        entity_id: name
        for entity_id, name in alert["names"].items()
        if entity_id in (alert["entity_id"], *alert["others"])
    }
    for entity_id in (alert["entity_id"], *alert["others"]):
        if entity_id.split(".", 1)[0] not in template.domains:
            raise AlertError("wrong_device")
    if alert["others"] and not template.many:
        raise AlertError("wrong_device")
    if template.second:
        if not (alert["second"] or "").startswith(f"{template.second[0]}."):
            raise AlertError("no_second")
    else:
        alert["second"] = None
    if not template.lasts and alert["popup"]["seconds"] == 0:
        # There is nothing to solve, so nothing would ever close the pop-up.
        alert["popup"]["seconds"] = 600
    # Water and smoke do not wait for Monday.
    alert["skip_days"] = [
        kind
        for kind in KINDS
        if kind in alert["skip_days"] and alert["template"] not in ALWAYS
    ]
    if template.kind == CHECK:
        alert["delay"] = 0
    if alert["navigate"] and not alert["path"]:
        raise AlertError("no_view")
    if alert["navigate"] and alert["screens"] == []:
        raise AlertError("no_screen")
    if alert["mobile"]["enabled"] and not alert["mobile"]["targets"]:
        raise AlertError("no_phone")
    if alert["mode"] == MODE_SILENT:
        if not (
            alert["popup"]["enabled"] or alert["mobile"]["enabled"] or alert["navigate"]
        ):
            raise AlertError("nowhere")
    elif not alert["speakers"]:
        raise AlertError("no_speaker")
    return alert
