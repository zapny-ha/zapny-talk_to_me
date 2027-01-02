"""What the weather will be like today.

Home Assistant already has the forecast; nothing is downloaded here. Nobody
reports ice directly, so it is only estimated from the temperature and moisture.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .templates import DAILY, HOURLY, SNOW, STORM, TEMPLATES, WET, number

_LOGGER = logging.getLogger(__name__)

# People leave in the next hours, so later frost does not matter in the morning.
ICE_HOURS = timedelta(hours=3)
# Rain late at night is not a reason to take an umbrella.
EVENING = 21
ICE_HUMIDITY = 80


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _when(entry: dict[str, Any]) -> datetime | None:
    moment = dt_util.parse_datetime(str(entry.get("datetime")))
    return dt_util.as_local(moment) if moment else None


def _falls(entry: dict[str, Any]) -> bool:
    """Does something fall from the sky, and is it likely enough?"""
    amount = _float(entry.get("precipitation"))
    chance = _float(entry.get("precipitation_probability"))
    if entry.get("condition") in WET:
        return chance is None or chance >= 30
    return bool(amount and (chance is None or chance >= 50))


def _is_ice(
    state: State, hours: list[dict[str, Any]], lowest: float, limit: float
) -> bool:
    """Cold, and there is something that can freeze."""
    if lowest >= limit:
        return False
    condition = state.state
    if condition in WET | SNOW | {"fog"} or any(
        _falls(hour) or hour.get("condition") in SNOW | {"fog"} for hour in hours
    ):
        return True
    humidity = [
        value
        for source in (state.attributes, *hours)
        if (value := _float(source.get("humidity"))) is not None
    ]
    # Without humidity it is better to warn than to stay silent.
    return not humidity or max(humidity) >= ICE_HUMIDITY


def judge(
    template: str,
    state: State,
    hours: list[dict[str, Any]],
    day: dict[str, Any] | None,
    threshold: float | None,
    now: datetime,
) -> tuple[bool, float | None]:
    """Return whether to speak today, and the temperature it is about."""
    local = dt_util.as_local(now)
    evening = max(local.replace(hour=EVENING, minute=0), local + ICE_HOURS)
    until = local + ICE_HOURS if template == "ice" else evening
    hours = [
        hour
        for hour in hours
        if (when := _when(hour))
        and local - timedelta(hours=1) < when <= until
        and when.date() == local.date()
    ]
    current = number(state)

    if template in ("ice", "heat"):
        found = [current, *(_float(hour.get("temperature")) for hour in hours)]
        if template == "heat" and day:
            found.append(_float(day.get("temperature")))
        known = [value for value in found if value is not None]
        if not known:
            raise HomeAssistantError(f"{state.entity_id} gives no temperature")
        if template == "heat":
            return max(known) > threshold, max(known)
        lowest = min(known)
        if state.domain != "weather":
            return lowest < threshold, lowest
        return _is_ice(state, hours, lowest, threshold), lowest

    # Hours are more exact; the whole day also counts the night.
    entries = hours or ([day] if day else [])
    if template == "rain":
        return state.state in WET or any(_falls(entry) for entry in entries), None
    wanted = SNOW if template == "snow" else STORM
    return (
        state.state in wanted
        or any(entry.get("condition") in wanted for entry in entries),
        None,
    )


async def async_weather_today(
    hass: HomeAssistant, alert: dict[str, Any], now: datetime
) -> tuple[bool, float | None]:
    """Ask for the forecast and decide."""
    entity_id = alert["entity_id"]
    state = hass.states.get(entity_id)
    if state is None or state.state in ("unavailable", "unknown"):
        raise HomeAssistantError(f"{entity_id} is not available")

    async def ask(kind: str) -> list[dict[str, Any]]:
        response = await hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": entity_id, "type": kind},
            blocking=True,
            return_response=True,
        )
        return response.get(entity_id, {}).get("forecast") or []

    hours: list[dict[str, Any]] = []
    day = None
    if state.domain == "weather":
        features = int(state.attributes.get("supported_features") or 0)
        wanted = [
            kind
            for flag, kind in ((HOURLY, "hourly"), (DAILY, "daily"))
            if features & flag
        ]
        answers: dict[str, list[dict[str, Any]]] = {}
        for kind in wanted:
            try:
                answers[kind] = await ask(kind)
            except HomeAssistantError as err:
                _LOGGER.debug("%s has no %s forecast now: %s", entity_id, kind, err)
        if wanted and not any(answers.values()):
            raise HomeAssistantError(f"{entity_id} gives no forecast")
        hours = answers.get("hourly", [])
        today = dt_util.as_local(now).date()
        day = next(
            (
                entry
                for entry in answers.get("daily", [])
                if (when := _when(entry)) and when.date() == today
            ),
            None,
        )
    threshold = alert["threshold"]
    if threshold is None:
        threshold = TEMPLATES[alert["template"]].threshold
    return judge(alert["template"], state, hours, day, threshold, now)
