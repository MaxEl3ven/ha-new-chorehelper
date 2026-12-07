"""Regression tests for the scheduling logic."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from conftest import TZ, complete, refresh


def at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=TZ)


# --- Issue #76: "after" chores behaved like "every" after completion ----------

def test_after_days_uses_completion_date(clock, make_chore):
    clock.set(date(2024, 10, 18))
    chore = make_chore(frequency="after-n-days", period=7.0, start_date="2024-10-14")
    refresh(chore)
    assert chore.next_due_date == date(2024, 10, 14)  # overdue
    complete(chore, at(date(2024, 10, 18)))
    assert chore.next_due_date == date(2024, 10, 25)
    assert chore.state == 7


def test_after_two_days_completed_late(clock, make_chore):
    clock.set(date(2025, 3, 5))
    chore = make_chore(frequency="after-n-days", period=2, start_date="2025-03-04")
    complete(chore, at(date(2025, 3, 5)))
    assert chore.next_due_date == date(2025, 3, 7)


# --- Issue #33: overdue the day after completing on the due day --------------

def test_every_weekly_not_overdue_after_midnight(clock, make_chore):
    clock.set(date(2025, 1, 4))  # Saturday
    chore = make_chore(
        frequency="every-n-weeks", period=1, chore_day="sat", start_date="2025-01-01"
    )
    refresh(chore)
    assert chore.state == 0
    complete(chore, at(date(2025, 1, 4), 10))
    assert chore.next_due_date == date(2025, 1, 11)
    clock.set(date(2025, 1, 5), 0, 0)  # midnight update
    refresh(chore)
    assert chore.state == 6
    assert not chore.overdue


def test_every_daily_completed_today(clock, make_chore):
    clock.set(date(2025, 6, 1), 9)
    chore = make_chore(frequency="every-n-days", period=1, start_date="2025-05-01")
    refresh(chore)
    assert chore.overdue_days == 31
    complete(chore, at(date(2025, 6, 1), 9))
    assert chore.state == 1


# --- Issue #61: months/years with float period produced no due date ---------

def test_after_months_float_period_with_month_range(clock, make_chore):
    clock.set(date(2024, 8, 10))
    chore = make_chore(
        frequency="after-n-months",
        period=6.0,
        start_date="2024-01-06",
        first_month="jul",
        last_month="sep",
    )
    complete(chore, at(date(2024, 7, 6)))
    assert chore.next_due_date is not None
    assert chore.next_due_date >= date(2025, 1, 6)
    assert chore.date_inside(chore.next_due_date)


def test_every_years_float_period(clock, make_chore):
    clock.set(date(2024, 8, 10))
    chore = make_chore(frequency="every-n-years", period=1.0, start_date="2023-07-28")
    refresh(chore)
    assert chore.next_due_date == date(2023, 7, 28)  # never completed: overdue
    complete(chore, at(date(2024, 8, 10)))
    assert chore.next_due_date == date(2025, 7, 28)


# --- Issue #63: empty stored date list crashed every update ------------------

def test_empty_stored_dates_do_not_crash(clock, make_chore):
    clock.set(date(2025, 2, 1))
    chore = make_chore(frequency="every-n-days", period=3, start_date="2025-01-01")
    chore._restore("5", {"add_dates": "", "remove_dates": " ", "offset_dates": "x"})
    refresh(chore)
    assert chore.next_due_date is not None
    assert chore.add_dates is None


def test_add_then_past_date_cleans_up(clock, make_chore):
    clock.set(date(2025, 2, 1))
    chore = make_chore(frequency="blank")
    chore._add_dates.add(date(2025, 2, 3))
    refresh(chore)
    assert chore.state == 2
    complete(chore, at(date(2025, 2, 3)))
    assert chore.add_dates is None
    assert chore.state is None
    refresh(chore)  # used to raise ValueError


# --- Manual changes take effect immediately ---------------------------------

def test_blank_chore_add_date(clock, make_chore):
    clock.set(date(2025, 2, 1))
    chore = make_chore(frequency="blank")
    refresh(chore)
    assert chore.state is None
    chore._add_dates.add(date(2025, 2, 10))
    refresh(chore)
    assert chore.next_due_date == date(2025, 2, 10)


def test_remove_and_offset(clock, make_chore):
    clock.set(date(2025, 3, 3))  # Monday
    chore = make_chore(
        frequency="every-n-weeks", period=1, chore_day="wed", start_date="2025-01-01"
    )
    complete(chore, at(date(2025, 3, 2)))
    assert chore.next_due_date == date(2025, 3, 5)
    chore._remove_dates.add(chore.next_due_date)
    refresh(chore)
    assert chore.next_due_date == date(2025, 3, 12)
    # offset twice without a date: offsets add up
    for _ in range(2):
        nxt = chore.next_due_date
        key, total = nxt, 1
        for original, existing in chore._offset_dates.items():
            if original + timedelta(days=existing) == nxt:
                key, total = original, existing + 1
        chore._offset_dates[key] = total
        refresh(chore)
    assert chore.next_due_date == date(2025, 3, 14)
    assert chore.offset_dates == "2025-03-12:2"


# --- Year boundaries ---------------------------------------------------------

def test_every_two_weeks_across_new_year(clock, make_chore):
    clock.set(date(2025, 11, 1))
    chore = make_chore(
        frequency="every-n-weeks",
        period=2,
        chore_day="mon",
        start_date="2025-11-03",
        forecast_dates=12,
    )
    refresh(chore)
    dates = chore.due_dates
    assert dates[0] == date(2025, 11, 3)
    assert all((b - a).days == 14 for a, b in zip(dates, dates[1:]))
    assert date(2025, 12, 29) in dates and date(2026, 1, 12) in dates


def test_every_five_months_across_years(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-months", period=5, day_of_month=10, start_date="2025-01-10"
    )
    refresh(chore)
    months = [(d.year, d.month) for d in chore.due_dates[:5]]
    assert months == [(2025, 1), (2025, 6), (2025, 11), (2026, 4), (2026, 9)]


# --- Monthly options -----------------------------------------------------------

def test_monthly_offset_applies_with_period_one(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-months",
        period=1,
        day_of_month=15,
        due_date_offset=-2,
        start_date="2025-01-01",
    )
    refresh(chore)
    assert chore.due_dates[:3] == [date(2025, 1, 13), date(2025, 2, 13), date(2025, 3, 13)]


def test_monthly_weekday_order_none_does_not_crash(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-months",
        period=1,
        chore_day="tue",
        weekday_order_number=None,
        start_date="2025-01-01",
    )
    refresh(chore)
    assert chore.next_due_date == date(2025, 1, 7)  # 1st Tuesday


def test_monthly_last_friday(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-months",
        period=1,
        chore_day="fri",
        weekday_order_number="-1",
        start_date="2025-01-01",
    )
    refresh(chore)
    assert chore.due_dates[:3] == [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 28)]


def test_monthly_last_week_in_december(clock, make_chore):
    clock.set(date(2025, 12, 1))
    chore = make_chore(
        frequency="every-n-months",
        period=1,
        chore_day="mon",
        weekday_order_number="-1",
        force_week_order_numbers=True,
        start_date="2025-12-01",
    )
    refresh(chore)
    assert chore.next_due_date == date(2025, 12, 29)


def test_monthly_day_31_short_month(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-months", period=1, day_of_month=31, start_date="2025-01-01"
    )
    refresh(chore)
    assert chore.due_dates[:3] == [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31)]


# --- Yearly ----------------------------------------------------------------

def test_yearly_feb_29(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-years", period=1, date="02/29", start_date="2024-01-01"
    )
    complete(chore, at(date(2025, 1, 1)))
    assert chore.next_due_date == date(2025, 2, 28)


# --- Seasonal range --------------------------------------------------------

def test_mowing_every_two_weeks_april_to_november(clock, make_chore):
    clock.set(date(2025, 11, 20))
    chore = make_chore(
        frequency="after-n-weeks",
        period=2,
        chore_day="sat",
        start_date="2025-04-05",
        first_month="apr",
        last_month="nov",
    )
    complete(chore, at(date(2025, 11, 22)))
    # The 2-week rhythm continues after the winter break.
    assert chore.next_due_date == date(2026, 4, 11)
    assert chore.next_due_date.weekday() == 5
    assert all(chore.date_inside(d) for d in chore.due_dates)


def test_forecast_count(clock, make_chore):
    clock.set(date(2025, 1, 1))
    chore = make_chore(
        frequency="every-n-days", period=1, start_date="2025-01-01", forecast_dates=3
    )
    refresh(chore)
    assert chore.due_dates == [date(2025, 1, d) for d in range(1, 5)]
