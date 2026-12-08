"""An entity for a single chore."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from dateutil.relativedelta import relativedelta
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_HIDDEN,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_NAME,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.restore_state import RestoreEntity

from . import const, helpers
from .const import LOGGER

MONTH_VALUES = [m["value"] for m in const.MONTH_OPTIONS]


class Chore(RestoreEntity):
    """Base class for all chore entities."""

    _attr_should_poll = False
    # Used for translated attribute names in the UI.
    _attr_translation_key = "chore"

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Read configuration and initialise class variables."""
        config = config_entry.options
        self.config_entry = config_entry
        self._attr_name = config_entry.title or config.get(CONF_NAME)
        self._hidden: bool = bool(config.get(ATTR_HIDDEN, False))
        self._manual: bool = bool(config.get(const.CONF_MANUAL, False))
        self._first_month = self._month_number(
            config.get(const.CONF_FIRST_MONTH), default=1
        )
        self._last_month = self._month_number(
            config.get(const.CONF_LAST_MONTH), default=12
        )
        self._icon_normal = config.get(const.CONF_ICON_NORMAL) or (
            const.DEFAULT_ICON_NORMAL
        )
        self._icon_today = config.get(const.CONF_ICON_TODAY) or self._icon_normal
        self._icon_tomorrow = config.get(const.CONF_ICON_TOMORROW) or self._icon_normal
        self._icon_overdue = config.get(const.CONF_ICON_OVERDUE) or self._icon_today
        self._date_format = config.get(
            const.CONF_DATE_FORMAT, const.DEFAULT_DATE_FORMAT
        )
        self._forecast_dates: int = max(
            helpers.to_int(config.get(const.CONF_FORECAST_DATES), 0) or 0, 0
        )
        self.show_overdue_today: bool = bool(
            config.get(const.CONF_SHOW_OVERDUE_TODAY, False)
        )
        self._frequency: str = config.get(const.CONF_FREQUENCY) or ""
        try:
            self._start_date: date | None = helpers.to_date(
                config.get(const.CONF_START_DATE)
            )
        except ValueError:
            self._start_date = None

        self._due_dates: list[date] = []
        self._next_due_date: date | None = None
        self._last_updated: datetime | None = None
        self.last_completed: datetime | None = None
        self._days: int | None = None
        self._overdue: bool = False
        self._overdue_days: int | None = None
        self._add_dates: set[date] = set()
        self._remove_dates: set[date] = set()
        self._offset_dates: dict[date, int] = {}
        self._attr_state = None
        self._attr_icon = self._icon_normal
        self._warned: bool = False

    @staticmethod
    def _month_number(value: Any, default: int) -> int:
        return MONTH_VALUES.index(value) + 1 if value in MONTH_VALUES else default

    # ------------------------------------------------------------------ HA hooks

    async def async_added_to_hass(self) -> None:
        """Restore state, register the chore and calculate the schedule."""
        await super().async_added_to_hass()
        self.hass.data[const.DOMAIN][const.SENSOR_PLATFORM][self.entity_id] = self

        if (state := await self.async_get_last_state()) is not None:
            self._restore(state.state, state.attributes)

        # Recalculate shortly after midnight every day.
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._async_new_day, hour=0, minute=0, second=1
            )
        )
        await self.async_refresh()

    def _restore(self, state: Any, attributes: dict[str, Any]) -> None:
        self.last_completed = helpers.parse_datetime(
            attributes.get(const.ATTR_LAST_COMPLETED)
        )
        self._add_dates = set(
            helpers.parse_date_list(attributes.get(const.ATTR_ADD_DATES))
        )
        self._remove_dates = set(
            helpers.parse_date_list(attributes.get(const.ATTR_REMOVE_DATES))
        )
        self._offset_dates = helpers.parse_offset_list(
            attributes.get(const.ATTR_OFFSET_DATES)
        )
        # Only relevant for chores with manual updates, which keep their state
        # until `update_state` is called.
        next_due = helpers.parse_datetime(attributes.get(const.ATTR_NEXT_DATE))
        self._next_due_date = next_due.date() if next_due else None
        self._days = helpers.to_int(state)
        self._attr_state = self._days
        self._overdue = bool(attributes.get(const.ATTR_OVERDUE, False))
        self._overdue_days = helpers.to_int(attributes.get(const.ATTR_OVERDUE_DAYS))

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the chore."""
        await super().async_will_remove_from_hass()
        chores = self.hass.data.get(const.DOMAIN, {}).get(const.SENSOR_PLATFORM, {})
        if chores.get(self.entity_id) is self:
            chores.pop(self.entity_id)
        async_dispatcher_send(self.hass, const.SIGNAL_CHORES_UPDATED)

    async def _async_new_day(self, _now: datetime) -> None:
        await self.async_refresh()

    async def async_update(self) -> None:
        """Handle `homeassistant.update_entity`."""
        self._recalculate(force_state=False)

    async def async_refresh(self, force_state: bool = False) -> None:
        """Recalculate due dates and state and publish them."""
        self._recalculate(force_state)
        self._publish()

    def _recalculate(self, force_state: bool) -> None:
        self._load_due_dates()
        self.hass.bus.async_fire(
            const.EVENT_CHORE_LOADED,
            {
                "entity_id": self.entity_id,
                "due_dates": helpers.dates_to_texts(self._due_dates),
            },
        )
        if force_state or not self._manual:
            self.update_state()

    @callback
    def _publish(self) -> None:
        self.async_write_ha_state()
        async_dispatcher_send(self.hass, const.SIGNAL_CHORES_UPDATED)

    # ------------------------------------------------------------- properties

    @property
    def unique_id(self) -> str:
        """Return a unique ID to use for this sensor."""
        if "unique_id" in self.config_entry.data:  # From legacy config
            return self.config_entry.data["unique_id"]
        return self.config_entry.entry_id

    @property
    def next_due_date(self) -> date | None:
        """Return next date attribute."""
        return self._next_due_date

    @property
    def due_dates(self) -> list[date]:
        """Return the calculated due dates."""
        return list(self._due_dates)

    @property
    def overdue(self) -> bool:
        """Return overdue attribute."""
        return self._overdue

    @property
    def overdue_days(self) -> int | None:
        """Return overdue_days attribute."""
        return self._overdue_days

    @property
    def offset_dates(self) -> str | None:
        """Return offset_dates attribute."""
        return helpers.offset_list_text(self._offset_dates)

    @property
    def add_dates(self) -> str | None:
        """Return add_dates attribute."""
        return helpers.date_list_text(self._add_dates)

    @property
    def remove_dates(self) -> str | None:
        """Return remove_dates attribute."""
        return helpers.date_list_text(self._remove_dates)

    @property
    def hidden(self) -> bool:
        """Return whether the chore is hidden from the calendar."""
        return self._hidden

    @property
    def last_updated(self) -> datetime | None:
        """Return when the state was last calculated."""
        return self._last_updated

    @property
    def DEVICE_CLASS(self) -> str:  # pylint: disable=invalid-name
        """Return the class of the sensor (used for state translations)."""
        return const.DEVICE_CLASS

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state attributes."""
        return {
            const.ATTR_LAST_COMPLETED: self.last_completed,
            const.ATTR_LAST_UPDATED: self.last_updated,
            const.ATTR_OVERDUE: self.overdue,
            const.ATTR_OVERDUE_DAYS: self.overdue_days,
            const.ATTR_NEXT_DATE: self.next_due_date,
            const.ATTR_OFFSET_DATES: self.offset_dates,
            const.ATTR_ADD_DATES: self.add_dates,
            const.ATTR_REMOVE_DATES: self.remove_dates,
            ATTR_UNIT_OF_MEASUREMENT: self._unit(),
            ATTR_DEVICE_CLASS: self.DEVICE_CLASS,
        }

    def _unit(self) -> str:
        """Return the unit in the language of Home Assistant."""
        singular = self._days in (1, -1)
        language = getattr(getattr(self.hass, "config", None), "language", "en")
        if str(language).lower().startswith("de"):
            return "Tag" if singular else "Tage"
        return "day" if singular else "days"

    def __repr__(self) -> str:
        """Return main sensor parameters."""
        return (
            f"{self.__class__.__name__}(name={self._attr_name}, "
            f"next_due_date={self._next_due_date}, days={self._days})"
        )

    # ------------------------------------------------------------- scheduling

    def _find_candidate_date(self, day1: date) -> date | None:
        """Return the first scheduled date on or after day1.

        Only based on the schedule, not on added/removed dates or month range.
        Must be implemented by each frequency.
        """
        raise NotImplementedError

    def _add_period_offset(self, start_date: date) -> date:
        """Return start_date moved by one period (used for "after" chores)."""
        return start_date + timedelta(days=1)

    def _due_date_offset_days(self) -> int:
        """Return a fixed number of days to move every scheduled date."""
        return 0

    @property
    def is_after_chore(self) -> bool:
        """Return True for chores scheduled relative to the last completion."""
        return self._frequency.startswith("after-")

    def date_inside(self, dat: date) -> bool:
        """Check if the date is inside the first and last month."""
        month = dat.month
        if self._first_month <= self._last_month:
            return self._first_month <= month <= self._last_month
        return self._first_month <= month or month <= self._last_month

    def move_to_range(self, day: date) -> date:
        """Move a date outside the month range to the start of the next range."""
        if self.date_inside(day):
            return day
        if day.month > self._first_month:
            return date(day.year + 1, self._first_month, 1)
        return date(day.year, self._first_month, 1)

    def _calculate_start_date(self) -> date:
        """Return the first day a due date can fall on.

        Every date on or before the last completion counts as done. Before this
        fix, completing a chore on its due day made it overdue again at midnight.
        """
        today = helpers.now().date()
        start_date = self._start_date or date(today.year - 1, 1, 1)
        if self.last_completed is not None:
            after_completion = self.last_completed.date() + timedelta(days=1)
            start_date = max(start_date, after_completion)
        return start_date

    def _calculate_schedule_start_date(self) -> date:
        """Return the date the repeating pattern is anchored to."""
        start_date = self._start_date or helpers.now().date()
        if self.is_after_chore and self.last_completed is not None:
            start_date = max(
                start_date, self._add_period_offset(self.last_completed.date())
            )
        return start_date

    def calculate_day1(self, day1: date, schedule_start_date: date) -> date:
        """Return the first day to look for a candidate date."""
        return max(day1, self._calculate_start_date(), schedule_start_date)

    def chore_schedule(self) -> list[date]:
        """Return the due dates: the first overdue one plus the forecast."""
        today = helpers.now().date()
        horizon = today + relativedelta(years=const.MAX_FORECAST_YEARS)
        due_dates: list[date] = []
        past_kept = False
        future_count = 0
        day = self._calculate_start_date()
        fixed_offset = timedelta(days=self._due_date_offset_days())

        for _ in range(const.MAX_PAST_SEARCH_ITERATIONS):
            try:
                candidate = self._find_candidate_date(day)
            except (TypeError, ValueError, OverflowError) as error:
                if not self._warned:
                    LOGGER.warning(
                        "(%s) Cannot calculate due dates: %s", self.name, error
                    )
                    self._warned = True
                break
            if candidate is None or candidate > horizon:
                break
            candidate = max(candidate, day)  # always make progress
            if (in_range := self.move_to_range(candidate)) != candidate:
                day = in_range
                continue
            day = candidate + timedelta(days=1)

            scheduled = candidate + fixed_offset
            due = scheduled + timedelta(days=self._offset_dates.get(scheduled, 0))
            if scheduled in self._remove_dates or due in self._remove_dates:
                continue
            if due < today:
                if past_kept:
                    continue  # one overdue date is enough
                past_kept = True
            else:
                future_count += 1
            due_dates.append(due)
            if future_count > self._forecast_dates:
                break

        due_dates.extend(d for d in self._add_dates if d not in self._remove_dates)
        return sorted(set(due_dates))

    def _load_due_dates(self) -> None:
        """Fill the due dates list."""
        self._due_dates = self.chore_schedule()

    def calendar_dates(self) -> list[date]:
        """Return the open (not yet completed) due dates."""
        start_date = self._calculate_start_date()
        return [d for d in self._due_dates if d >= start_date]

    def get_next_due_date(
        self, start_date: date, ignore_today: bool = False
    ) -> date | None:
        """Return the first due date on or after start_date."""
        del ignore_today  # kept for backwards compatibility
        for due in self._due_dates:
            if due >= start_date:
                return due
        return None

    def update_state(self) -> None:
        """Pick the next due date and update the state and attributes."""
        self._last_updated = helpers.now()
        today = self._last_updated.date()
        start_date = self._calculate_start_date()
        self._next_due_date = self.get_next_due_date(start_date)

        if self._next_due_date is not None:
            self._days = (self._next_due_date - today).days
            LOGGER.debug(
                "(%s) Next due date %s, in %d days",
                self.name,
                self._next_due_date,
                self._days,
            )
            self._attr_state = self._days
            if self._days < 0:
                self._attr_icon = self._icon_overdue
            elif self._days == 0:
                self._attr_icon = self._icon_today
            elif self._days == 1:
                self._attr_icon = self._icon_tomorrow
            else:
                self._attr_icon = self._icon_normal
            self._overdue = self._days < 0
            self._overdue_days = max(-self._days, 0)
        else:
            self._days = None
            self._attr_state = None
            self._attr_icon = self._icon_normal
            self._overdue = False
            self._overdue_days = None

        # Forget manual changes that are in the past.
        self._add_dates = {d for d in self._add_dates if d >= start_date}
        self._remove_dates = {d for d in self._remove_dates if d >= start_date}
        self._offset_dates = {
            d: o
            for d, o in self._offset_dates.items()
            if d >= start_date or d + timedelta(days=o) >= start_date
        }

    # ---------------------------------------------------------------- actions

    async def async_complete(self, completed: datetime) -> None:
        """Mark the chore as completed and reschedule."""
        self.last_completed = completed
        await self.async_refresh(force_state=True)

    async def add_date(self, chore_date: date) -> None:
        """Add a due date."""
        self._remove_dates.discard(chore_date)
        self._add_dates.add(chore_date)
        await self.async_refresh(force_state=True)

    async def remove_date(self, chore_date: date | None = None) -> None:
        """Remove (skip) a due date; the next due date if none is given."""
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            raise HomeAssistantError(
                translation_domain=const.DOMAIN,
                translation_key="no_due_date",
                translation_placeholders={"name": str(self.name)},
            )
        self._add_dates.discard(chore_date)
        self._remove_dates.add(chore_date)
        await self.async_refresh(force_state=True)

    async def offset_date(self, offset: int, chore_date: date | None = None) -> None:
        """Move a due date by a number of days; the next due date if none given."""
        if chore_date is None:
            chore_date = self.next_due_date
        if chore_date is None:
            raise HomeAssistantError(
                translation_domain=const.DOMAIN,
                translation_key="no_due_date",
                translation_placeholders={"name": str(self.name)},
            )
        # If the date was already moved, adjust the existing offset instead.
        key, total = chore_date, offset
        for original, existing in self._offset_dates.items():
            if original + timedelta(days=existing) == chore_date:
                key, total = original, existing + offset
                break
        if total == 0:
            self._offset_dates.pop(key, None)
        else:
            self._offset_dates[key] = total
        await self.async_refresh(force_state=True)
