"""Weekends, public holidays and school breaks.

Dates come from the "holidays" library that Home Assistant uses as well. It counts
them at home, without the internet. Where it does not know the school breaks, the
user can pick a calendar. A day nobody knows about is an ordinary day: it is better
to say something during a break than to stay silent on a working day.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from .manager import Manager

_LOGGER = logging.getLogger(__name__)

WEEKEND = "weekend"
HOLIDAY = "holiday"
SCHOOL = "school"
KINDS = (WEEKEND, HOLIDAY, SCHOOL)

# How far a calendar is read, and how soon a missing plan is worth a warning.
AHEAD = timedelta(days=150)
SOON = timedelta(days=45)


def _pick(supported: tuple[str, ...], language: str) -> str | None:
    """Return the library's code for a language, if it has it."""
    for code in supported or ():
        if code.split("_")[0] == language:
            return code
    return None


def count_days(
    country: str, region: str, language: str, years: tuple[int, ...]
) -> dict[str, Any]:
    """Count holidays and school breaks. Slow, runs outside of the event loop."""
    import holidays

    supported = {  # Every country is listed a second time by a longer code.
        code for code in holidays.list_supported_countries() if len(code) == 2
    }
    result: dict[str, Any] = {
        "countries": sorted(supported),
        "regions": [],
        "knows_school": False,
        HOLIDAY: {},
        SCHOOL: {},
    }
    if country not in supported:
        return result
    source = getattr(holidays, country)
    codes = [str(code) for code in source.subdivisions]
    names: dict[str, str] = {}
    for alias, code in getattr(source, "subdivisions_aliases", {}).items():
        names[code] = max(names.get(code, ""), alias, key=len)
    result["regions"] = [{"id": code, "name": names.get(code, code)} for code in codes]
    region = region if region in codes else ""
    spoken = _pick(source.supported_languages, language)

    def days(subdivision: str | None, category: str | None) -> dict[date, str]:
        options: dict[str, Any] = {"years": years, "subdiv": subdivision}
        if category:
            options["categories"] = (category,)
        if spoken:
            options["language"] = spoken
        return dict(holidays.country_holidays(country, **options).items())

    result[HOLIDAY] = days(region or None, None)
    if SCHOOL in source.supported_categories:
        if region or not codes:
            result[SCHOOL] = days(region or None, SCHOOL)
        else:
            # Without a region only what the whole country has in common.
            first, *others = [days(code, SCHOOL) for code in codes]
            result[SCHOOL] = {
                day: name
                for day, name in first.items()
                if all(day in other for other in others)
            }
        result["knows_school"] = bool(result[SCHOOL])
    return result


def _event_days(event: dict[str, Any]) -> list[date]:
    """Return all days a calendar event touches."""
    start, end = str(event["start"]), str(event["end"])
    first = date.fromisoformat(start[:10])
    last = date.fromisoformat(end[:10])
    if len(start) > 10:
        begins, ends = datetime.fromisoformat(start), datetime.fromisoformat(end)
        first = dt_util.as_local(begins).date()
        last = dt_util.as_local(ends - timedelta(seconds=1)).date()
    else:
        last -= timedelta(days=1)  # An all-day event ends the next day.
    return [first + timedelta(days=i) for i in range(max(0, (last - first).days) + 1)]


class Days:
    """Know which days are special in this home."""

    def __init__(self, hass: HomeAssistant, manager: Manager) -> None:
        """Start with ordinary days only."""
        self.hass = hass
        self.manager = manager
        self.found: dict[str, dict[date, str]] = {HOLIDAY: {}, SCHOOL: {}}
        self._facts: dict[str, Any] = {}
        self._failed: set[str] = set()

    @property
    def country(self) -> str:
        """Return the chosen country, or the one of Home Assistant."""
        return (
            self.manager.settings["days"]["country"] or self.hass.config.country or ""
        )

    def is_skipped(self, day: date, skip: list[str]) -> bool:
        """Should an alert stay silent on this day?"""
        return (WEEKEND in skip and day.weekday() >= 5) or any(
            kind in skip and day in self.found[kind] for kind in (HOLIDAY, SCHOOL)
        )

    async def async_refresh(self) -> None:
        """Count or read the days again."""
        settings = self.manager.settings["days"]
        today = dt_util.now().date()
        try:
            self._facts = await self.hass.async_add_executor_job(
                count_days,
                self.country,
                settings["region"],
                self.manager.language,
                (today.year, today.year + 1),
            )
        except Exception:
            # A new version of the library must not stop the alerts.
            _LOGGER.warning("Could not count holidays", exc_info=True)
            self._facts = {}
        for kind in (HOLIDAY, SCHOOL):
            if not (calendar := settings[f"{kind}_calendar"]):
                self._failed.discard(kind)
                self.found[kind] = self._facts.get(kind, {})
                continue
            try:
                self.found[kind] = await self._async_read(calendar, today)
                self._failed.discard(kind)
            except (HomeAssistantError, ValueError, KeyError) as err:
                # Keep what was read before.
                _LOGGER.debug("%s did not answer: %s", calendar, err)
                self._failed.add(kind)

    @property
    def incomplete(self) -> bool:
        """Did a calendar not answer, so that it is worth asking again soon?"""
        return bool(self._failed)

    async def _async_read(self, calendar: str, today: date) -> dict[date, str]:
        start = dt_util.start_of_local_day(today)
        response = await self.hass.services.async_call(
            "calendar",
            "get_events",
            {
                "entity_id": calendar,
                "start_date_time": start,
                "end_date_time": start + AHEAD,
            },
            blocking=True,
            return_response=True,
        )
        return {
            day: event.get("summary") or ""
            for event in response.get(calendar, {}).get("events", [])
            for day in _event_days(event)
        }

    @callback
    def describe(self) -> dict[str, Any]:
        """Tell the panel what is known, so that the user can check it."""
        today = dt_util.now().date()
        result: dict[str, Any] = {
            "country": self.country,
            "countries": self._facts.get("countries", []),
            "regions": self._facts.get("regions", []),
        }
        settings = self.manager.settings["days"]
        for kind in (HOLIDAY, SCHOOL):
            days = self.found[kind]
            coming = sorted(day for day in days if day >= today)
            following = None
            if coming:
                last = coming[0]
                while kind == SCHOOL and last + timedelta(days=1) in days:
                    last += timedelta(days=1)
                following = {
                    "from": coming[0].isoformat(),
                    "to": last.isoformat(),
                    "name": days[coming[0]],
                }
            problem = None
            if settings[f"{kind}_calendar"]:
                if kind in self._failed:
                    problem = "calendar_failed"
                elif not coming:
                    problem = "calendar_empty"
            elif not self.country:
                problem = "no_country"
            elif not days:
                problem = "no_dates"
            elif not coming or coming[-1] < today + SOON:
                problem = "dates_end"
            elif (
                kind == SCHOOL
                and result["regions"]
                and not any(
                    item["id"] == settings["region"] for item in result["regions"]
                )
            ):
                problem = "no_region"
            result[kind] = {"next": following, "problem": problem}
        return result
