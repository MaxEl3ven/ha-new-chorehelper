"""Sensor platform for chore_helper."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import const
from .chore import Chore
from .chore_blank import BlankChore
from .chore_daily import DailyChore
from .chore_monthly import MonthlyChore
from .chore_weekly import WeeklyChore
from .chore_yearly import YearlyChore
from .const import LOGGER

FREQUENCY_CLASSES: dict[str, type[Chore]] = {
    "every-n-days": DailyChore,
    "every-n-weeks": WeeklyChore,
    "every-n-months": MonthlyChore,
    "every-n-years": YearlyChore,
    "after-n-days": DailyChore,
    "after-n-weeks": WeeklyChore,
    "after-n-months": MonthlyChore,
    "after-n-years": YearlyChore,
    "blank": BlankChore,
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the chore entity of a config entry."""
    frequency = config_entry.options.get(const.CONF_FREQUENCY)
    chore_class = FREQUENCY_CLASSES.get(frequency)
    if chore_class is None:
        LOGGER.error("(%s) Unknown frequency %s", config_entry.title, frequency)
        return
    async_add_entities([chore_class(config_entry)])
