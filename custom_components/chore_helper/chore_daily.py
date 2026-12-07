"""Entity for a daily chore."""

from __future__ import annotations

from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry

from . import const, helpers
from .chore import Chore


class DailyChore(Chore):
    """Chore every / after n days."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for daily chores."""
        super().__init__(config_entry)
        self._period: int = max(
            helpers.to_int(config_entry.options.get(const.CONF_PERIOD), 1) or 1, 1
        )

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + timedelta(days=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        schedule_start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, schedule_start_date)
        remainder = (day1 - schedule_start_date).days % self._period
        if remainder == 0:
            return day1
        return day1 + timedelta(days=self._period - remainder)
