"""Set of functions to handle date and text conversion."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import homeassistant.util.dt as dt_util
import voluptuous as vol
from dateutil.parser import ParserError, parse

from .const import LOGGER


def now() -> datetime:
    """Return current date and time in the local time zone. Patched in tests."""
    return dt_util.now()


def to_local_date(value: datetime | date) -> date:
    """Return the local calendar date of a date or (aware) datetime."""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return dt_util.as_local(value).date()
        return value.date()
    return value


def to_date(day: Any) -> date:
    """Convert datetime or ISO text to date."""
    if day is None or day == "":
        raise ValueError("No date")
    if isinstance(day, datetime):
        return day.date()
    if isinstance(day, date):
        return day
    return date.fromisoformat(str(day)[:10])


def to_int(value: Any, default: int | None = None) -> int | None:
    """Convert config values (the UI stores numbers as floats) to int."""
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def parse_datetime(text: Any) -> datetime | None:
    """Parse text to a timezone-aware local datetime."""
    if text is None or text == "":
        return None
    if isinstance(text, datetime):
        parsed = text
    else:
        try:
            parsed = parse(str(text))
        except (ParserError, TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=now().tzinfo)
    return dt_util.as_local(parsed)


def parse_date_list(text: Any) -> list[date]:
    """Parse a space separated list of ISO dates, ignoring empty or bad tokens.

    Earlier versions could store an empty string here, which then crashed every
    update with "time data '' does not match format '%Y-%m-%d'".
    """
    if not text:
        return []
    result: set[date] = set()
    for token in str(text).split():
        try:
            result.add(date.fromisoformat(token))
        except ValueError:
            LOGGER.warning("Ignoring invalid stored date %r", token)
    return sorted(result)


def parse_offset_list(text: Any) -> dict[date, int]:
    """Parse a space separated list of `YYYY-MM-DD:offset` tokens."""
    if not text:
        return {}
    result: dict[date, int] = {}
    for token in str(text).split():
        day, _, offset = token.partition(":")
        try:
            result[date.fromisoformat(day)] = int(offset)
        except ValueError:
            LOGGER.warning("Ignoring invalid stored offset %r", token)
    return result


def date_list_text(dates: list[date] | set[date]) -> str | None:
    """Serialise dates to the stored text format (None when empty)."""
    if not dates:
        return None
    return " ".join(d.isoformat() for d in sorted(dates))


def offset_list_text(offsets: dict[date, int]) -> str | None:
    """Serialise offsets to the stored text format (None when empty)."""
    if not offsets:
        return None
    return " ".join(f"{d.isoformat()}:{offsets[d]}" for d in sorted(offsets))


def dates_to_texts(dates: list[date]) -> list[str]:
    """Convert list of dates to texts."""
    return [record.isoformat() for record in dates]


def parse_month_day(value: Any) -> tuple[int, int] | None:
    """Parse a `MM/DD` text into (month, day). Accepts 02/29."""
    if value is None or str(value).strip() in ("", "0", "0/0"):
        return None
    try:
        month_text, day_text = str(value).strip().split("/")
        month, day = int(month_text), int(day_text)
        # Year 2000 is a leap year, so 02/29 is accepted.
        date(2000, month, day)
    except ValueError as error:
        raise ValueError(f"Invalid month/day: {value}") from error
    return month, day


def month_day_text(value: Any) -> str:
    """Validate format month/day."""
    if value is None or value == "":
        return ""
    try:
        parsed = parse_month_day(value)
    except ValueError as error:
        raise vol.Invalid(f"Invalid date: {value}") from error
    if parsed is None:
        return ""
    return f"{parsed[0]:02d}/{parsed[1]:02d}"
