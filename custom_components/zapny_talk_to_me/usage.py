"""Find out which lights, switches and players are really used.

Reads only the history that Home Assistant keeps at home. Devices that are quiet
by nature, such as smoke detectors or windows in winter, are never judged by it.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

JUDGED = ("light", "switch", "media_player")
# A shorter history says little.
ENOUGH = 5 * 86400


def judge(
    counts: dict[str, tuple[int, int]], oldest: float | None, now: float
) -> set[str]:
    """Return what was not used, from (different states, all records)."""
    if oldest is None or now - oldest < ENOUGH:
        return set()
    unused = {
        entity_id
        for entity_id, (different, records) in counts.items()
        if records and different < 2
    }
    # When nothing of a kind was used, its history is probably not kept.
    return {
        entity_id
        for entity_id in unused
        if any(
            other not in unused and other.split(".")[0] == entity_id.split(".")[0]
            for other, (_different, records) in counts.items()
            if records
        )
    }


async def async_find_unused(hass: HomeAssistant) -> set[str]:
    """Return lights, switches and players that nobody used lately."""
    if "recorder" not in hass.config.components:
        return set()
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.db_schema import States, StatesMeta
    from homeassistant.components.recorder.util import session_scope
    from sqlalchemy import case, distinct, func, select

    wanted = hass.states.async_entity_ids(JUDGED)

    def read() -> tuple[dict[str, tuple[int, int]], float | None]:
        useful = case(
            (States.state.in_(("unavailable", "unknown", "")), None),
            else_=States.state,
        )
        counts = {}
        with session_scope(hass=hass, read_only=True) as session:
            oldest = session.execute(select(func.min(States.last_updated_ts))).scalar()
            for start in range(0, len(wanted), 200):
                rows = session.execute(
                    select(
                        StatesMeta.entity_id,
                        func.count(distinct(useful)),
                        func.count(),
                    )
                    .join(States, States.metadata_id == StatesMeta.metadata_id)
                    .where(StatesMeta.entity_id.in_(wanted[start : start + 200]))
                    .group_by(StatesMeta.entity_id)
                )
                counts.update({row[0]: (row[1], row[2]) for row in rows})
        return counts, oldest

    try:
        counts, oldest = await get_instance(hass).async_add_executor_job(read)
    except Exception:
        # Suggestions work without it, only less tidy.
        _LOGGER.warning("Could not read the history of devices", exc_info=True)
        return set()
    return judge(counts, oldest, dt_util.utcnow().timestamp())
