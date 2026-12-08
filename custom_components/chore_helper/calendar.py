"""Chore Helper calendar: one shared calendar showing every visible chore."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import helpers
from .const import (
    DATA_CALENDAR_OWNER,
    DOMAIN,
    LOGGER,
    SENSOR_PLATFORM,
    SIGNAL_CHORES_UPDATED,
)

if TYPE_CHECKING:
    from .chore import Chore


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the shared chore calendar, once, from whichever chore loads first."""
    data = hass.data[DOMAIN]
    if data.get(DATA_CALENDAR_OWNER) is not None:
        return
    data[DATA_CALENDAR_OWNER] = config_entry.entry_id
    LOGGER.debug("Creating chore calendar (owned by %s)", config_entry.title)
    async_add_entities([ChoreCalendar()])


def chore_events(
    hass: HomeAssistant, start_date: date, end_date: date
) -> list[CalendarEvent]:
    """Return all-day events for every visible chore between two dates."""
    events: list[CalendarEvent] = []
    today = helpers.now().date()
    chores: dict[str, Chore] = hass.data.get(DOMAIN, {}).get(SENSOR_PLATFORM, {})
    for chore in list(chores.values()):
        if chore.hidden:
            continue
        name = chore.name or "Unknown"
        seen: set[date] = set()
        for due in chore.calendar_dates():
            if chore.show_overdue_today and due < today:
                due = today
            if due in seen or not start_date <= due <= end_date:
                continue
            seen.add(due)
            events.append(
                CalendarEvent(
                    summary=name,
                    start=due,
                    end=due + timedelta(days=1),
                    uid=f"{chore.unique_id}_{due.isoformat()}",
                )
            )
    events.sort(key=lambda event: (event.start, event.summary))
    return events


class ChoreCalendar(CalendarEntity):
    """The chore helper calendar."""

    # Name comes from the translations ("Chores" / "Aufgaben"). Existing
    # installations keep the entity id calendar.chores.
    _attr_has_entity_name = True
    _attr_translation_key = "chores"
    _attr_unique_id = f"{DOMAIN}_calendar"
    _attr_icon = "mdi:broom"

    async def async_added_to_hass(self) -> None:
        """Refresh whenever any chore changes."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_CHORES_UPDATED, self._async_chores_updated
            )
        )

    @callback
    def _async_chores_updated(self) -> None:
        self.async_write_ha_state()

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next upcoming chore."""
        today = helpers.now().date()
        upcoming = chore_events(self.hass, today, today + timedelta(days=3660))
        if upcoming:
            return upcoming[0]
        # Nothing ahead: show the oldest overdue chore, if any.
        overdue = chore_events(self.hass, date.min, today)
        return overdue[0] if overdue else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return all chores in a time frame."""
        start = helpers.to_local_date(start_date)
        # The end is exclusive: an all-day event on `end` is outside the range.
        end = helpers.to_local_date(end_date - timedelta(microseconds=1))
        return chore_events(hass, start, end)
