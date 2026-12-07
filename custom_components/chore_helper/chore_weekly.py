"""Entity for a weekly chore."""

from __future__ import annotations

from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const, helpers
from .chore import Chore


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


class WeeklyChore(Chore):
    """Chore every / after n weeks, optionally on a fixed weekday."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for weekly chores."""
        super().__init__(config_entry)
        config = config_entry.options
        chore_day = config.get(const.CONF_CHORE_DAY)
        self._chore_day: str | None = chore_day if chore_day in WEEKDAYS else None
        self._period: int = max(
            helpers.to_int(config.get(const.CONF_PERIOD), 1) or 1, 1
        )
        self._first_week: int = (
            helpers.to_int(config.get(const.CONF_FIRST_WEEK), 1) or 1
        )

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(weeks=self._period)

    def _find_candidate_date(self, day1: date) -> date | None:
        start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, start_date)
        if self._chore_day is not None:
            day_index = WEEKDAYS.index(self._chore_day)
        else:  # no chore day: repeat the weekday of the start date
            day_index = start_date.weekday()

        # Count whole weeks instead of ISO week numbers, which broke the
        # "every n weeks" rhythm at the turn of the year (week 52/53 -> 1).
        start_monday = _monday(start_date)
        week = _monday(day1)
        while True:
            weeks_since_start = (week - start_monday).days // 7
            if weeks_since_start % self._period == 0:
                candidate = week + timedelta(days=day_index)
                if candidate >= day1:
                    return candidate
            week += timedelta(weeks=1)
