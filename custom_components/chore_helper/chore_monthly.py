"""Entity for a monthly chore."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import WEEKDAYS

from . import const, helpers
from .chore import Chore


def _month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def _first_of_next_month(day: date) -> date:
    return date(day.year, day.month, 1) + relativedelta(months=1)


class MonthlyChore(Chore):
    """Chore every / after n months.

    Possible patterns, in order of precedence:
    - nth weekday of the month (e.g. 2nd Tuesday, or last Friday)
    - weekday in the nth week of the month (force_week_order_numbers)
    - a fixed day of the month
    - the day of the month of the start date
    """

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read parameters specific for monthly chores."""
        super().__init__(config_entry)
        config = config_entry.options
        day_of_month = helpers.to_int(config.get(const.CONF_DAY_OF_MONTH))
        self._day_of_month: int | None = (
            day_of_month if day_of_month is not None and day_of_month > 0 else None
        )
        chore_day = config.get(const.CONF_CHORE_DAY)
        self._chore_day: str | None = chore_day if chore_day in WEEKDAYS else None
        self._monthly_force_week_numbers = bool(
            config.get(const.CONF_FORCE_WEEK_NUMBERS, False)
        )
        self._due_date_offset: int = (
            helpers.to_int(config.get(const.CONF_DUE_DATE_OFFSET), 0) or 0
        )
        # "None" in the UI is stored as None or 0: means "1st".
        self._order_number: int = (
            helpers.to_int(config.get(const.CONF_WEEKDAY_ORDER_NUMBER), 1) or 1
        )
        self._period: int = max(
            helpers.to_int(config.get(const.CONF_PERIOD), 1) or 1, 1
        )

    # Kept for backwards compatibility with code/tests using the old attributes.
    @property
    def _weekday_order_number(self) -> int | None:
        return None if self._monthly_force_week_numbers else self._order_number

    @property
    def _week_order_number(self) -> int | None:
        return self._order_number if self._monthly_force_week_numbers else None

    @staticmethod
    def viable_weeks_in_month(
        date_of_month: date,
        chore_day: int,
        last_week_must_contain_chore_day: bool = False,
    ) -> int:
        """Return the number of (calendar) weeks in the month."""
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        last_of_month = first_of_month + relativedelta(day=31)
        first_monday = first_of_month - timedelta(days=first_of_month.weekday())
        if last_week_must_contain_chore_day:
            offset = (last_of_month.weekday() - chore_day) % 7
            last_day = last_of_month - timedelta(days=offset)
        else:
            last_day = last_of_month
        last_monday = last_day - timedelta(days=last_day.weekday())
        return (last_monday - first_monday).days // 7 + 1

    @staticmethod
    def nth_week_date(week_number: int, date_of_month: date, chore_day: int) -> date:
        """Return the chore weekday in the nth calendar week of the month.

        The result can fall into the previous or next month (that's the point
        of "week numbers" mode). Negative numbers count from the end.
        """
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        if week_number < 0:
            week_number = max(
                MonthlyChore.viable_weeks_in_month(date_of_month, chore_day)
                + week_number
                + 1,
                1,
            )
        first_monday = first_of_month - timedelta(days=first_of_month.weekday())
        return first_monday + timedelta(days=chore_day + (week_number - 1) * 7)

    @staticmethod
    def nth_weekday_date(
        weekday_number: int, date_of_month: date, chore_day: int
    ) -> date:
        """Return the nth chore weekday of the month (negative: from the end).

        Clamped to the month: a 5th weekday that doesn't exist becomes the last.
        """
        first_of_month = date(date_of_month.year, date_of_month.month, 1)
        last_of_month = first_of_month + relativedelta(day=31)
        first = first_of_month + timedelta(
            days=(chore_day - first_of_month.weekday()) % 7
        )
        last = last_of_month - timedelta(days=(last_of_month.weekday() - chore_day) % 7)
        if weekday_number > 0:
            candidate = first + timedelta(weeks=weekday_number - 1)
            return min(candidate, last)
        candidate = last + timedelta(weeks=weekday_number + 1)
        return max(candidate, first)

    def _date_in_month(self, month: date, schedule_start_date: date) -> date:
        """Return the scheduled date belonging to the given month."""
        if self._chore_day is not None:
            weekday = WEEKDAYS.index(self._chore_day)
            if self._monthly_force_week_numbers:
                return self.nth_week_date(self._order_number, month, weekday)
            return self.nth_weekday_date(self._order_number, month, weekday)
        day = self._day_of_month or schedule_start_date.day
        return date(
            month.year, month.month, min(day, monthrange(month.year, month.month)[1])
        )

    def _monthly_candidate(self, day1: date, start_date: date) -> tuple[date, int]:
        """Return the first date on/after day1 and the month it belongs to."""
        month = date(day1.year, day1.month, 1)
        for _ in range(3):
            candidate = self._date_in_month(month, start_date)
            if candidate >= day1:
                return candidate, month.month
            month = _first_of_next_month(month)
        return self._date_in_month(month, start_date), month.month

    def _add_period_offset(self, start_date: date) -> date:
        return start_date + relativedelta(months=self._period)

    def _due_date_offset_days(self) -> int:
        return self._due_date_offset

    def _find_candidate_date(self, day1: date) -> date | None:
        schedule_start_date = self._calculate_schedule_start_date()
        day1 = self.calculate_day1(day1, schedule_start_date)
        if self.last_completed is not None:
            completed = self.last_completed.date()
            # Completed early in a month: that month's occurrence is done.
            if (completed.year, completed.month) == (day1.year, day1.month):
                day1 = _first_of_next_month(day1)

        start_index = _month_index(schedule_start_date)
        month = date(day1.year, day1.month, 1)
        # Begin one month early: in week-number mode a month's date can fall
        # into the end of the previous month.
        month -= relativedelta(months=1)
        for _ in range(self._period * 3 + 3):
            if (_month_index(month) - start_index) % self._period == 0:
                candidate = self._date_in_month(month, schedule_start_date)
                if candidate >= day1:
                    return candidate
            month = _first_of_next_month(month)
        # Fallback: search further month by month (should not be reached).
        for _ in range(self._period * 24):
            if (_month_index(month) - start_index) % self._period == 0:
                candidate = self._date_in_month(month, schedule_start_date)
                if candidate >= day1:
                    return candidate
            month = _first_of_next_month(month)
        return None
