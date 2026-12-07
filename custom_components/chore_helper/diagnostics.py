"""Diagnostics support for Chore Helper."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const, helpers


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    chores = hass.data.get(const.DOMAIN, {}).get(const.SENSOR_PLATFORM, {})
    chore = next(
        (c for c in chores.values() if c.config_entry.entry_id == entry.entry_id),
        None,
    )
    data: dict[str, Any] = {"config_entry": entry.as_dict()}
    if chore is not None:
        data.update(
            {
                "entity_id": chore.entity_id,
                "state": chore.state,
                "attributes": chore.extra_state_attributes,
                "due_dates": helpers.dates_to_texts(chore.due_dates),
            }
        )
    return data
