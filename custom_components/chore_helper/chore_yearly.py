"""Entity for a yearly chore."""

from __future__ import annotations

import calendar
from datetime import date

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry

from . import const, helpers
from .chore import Chore


def _safe_date(year: int, month: int, day: int) -> date:
    """Build a date, using Feb 28 for Feb 29 in non-leap years."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


class YearlyChore(Chore):
    """Chore every / after n years."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for yearly chores."""
        super().__init__(config_entry)
        config = config_entry.options
        self._period: int = max(
            helpers.to_int(config.get(const.CONF_PERIOD), 1) or 1, 1
        )
        try:
            self._month_day = helpers.parse_month_day(config.get(const.CONF_DATE))
        except ValueError:
            self._month_day = None

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(years=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        month, day = self._month_day or (start_date.month, start_date.day)

        year = max(day1.year, start_date.year)
        remainder = (year - start_date.year) % self._period
        if remainder:
            year += self._period - remainder
        candidate = _safe_date(year, month, day)
        if candidate < day1:
            candidate = _safe_date(year + self._period, month, day)
        return candidate
