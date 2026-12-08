"""Custom integration to manage household chores with Home Assistant.

For more details about this integration, please refer to
https://github.com/VolantisDev/ha-chore-helper
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

import homeassistant.helpers.config_validation as cv
import homeassistant.util.dt as dt_util
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from . import const
from .const import LOGGER

if TYPE_CHECKING:
    from .chore import Chore

PLATFORMS: list[Platform] = [Platform.SENSOR]

# All configuration happens in the UI. Old YAML is ignored with a warning.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(const.DOMAIN)

ENTITY_IDS = vol.All(cv.ensure_list, [cv.entity_id])

COMPLETE_NOW_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): ENTITY_IDS,
        vol.Optional(const.ATTR_LAST_COMPLETED): cv.datetime,
    }
)

UPDATE_STATE_SCHEMA = vol.Schema({vol.Required(CONF_ENTITY_ID): ENTITY_IDS})

ADD_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): ENTITY_IDS,
        vol.Required(const.CONF_DATE): cv.date,
    }
)

REMOVE_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): ENTITY_IDS,
        vol.Optional(const.CONF_DATE): cv.date,
    }
)

OFFSET_DATE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ENTITY_ID): ENTITY_IDS,
        vol.Optional(const.CONF_DATE): cv.date,
        vol.Required(const.CONF_OFFSET): vol.All(
            vol.Coerce(int), vol.Range(min=-31, max=31)
        ),
    }
)


def _domain_data(hass: HomeAssistant) -> dict:
    """Return (and initialise) the integration's shared data."""
    data = hass.data.setdefault(const.DOMAIN, {})
    data.setdefault(const.SENSOR_PLATFORM, {})
    return data


def _chores_for_call(hass: HomeAssistant, call: ServiceCall) -> list[Chore]:
    """Resolve the entity ids of a service call to chore entities."""
    chores: dict = _domain_data(hass)[const.SENSOR_PLATFORM]
    found: list[Chore] = []
    missing: list[str] = []
    for entity_id in call.data.get(CONF_ENTITY_ID, []):
        if entity_id in chores:
            found.append(chores[entity_id])
        else:
            missing.append(entity_id)
    if missing:
        raise HomeAssistantError(
            translation_domain=const.DOMAIN,
            translation_key="unknown_chore",
            translation_placeholders={"entity_ids": ", ".join(missing)},
        )
    return found


def _as_local(value: datetime | date) -> datetime:
    """Interpret a user supplied date/time in the local time zone.

    `cv.datetime` returns naive datetimes. `dt_util.as_local` would treat those
    as UTC and shift them, which moved late-evening completions to the next day.
    """
    if not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    if value.tzinfo is None:
        return value.replace(tzinfo=dt_util.now().tzinfo)
    return dt_util.as_local(value)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register services and initialise the shared data structure."""
    _domain_data(hass)

    async def handle_complete(call: ServiceCall) -> None:
        last_completed = call.data.get(const.ATTR_LAST_COMPLETED)
        completed = _as_local(last_completed) if last_completed else dt_util.now()
        for chore in _chores_for_call(hass, call):
            LOGGER.debug("complete %s at %s", chore.entity_id, completed)
            await chore.async_complete(completed)

    async def handle_update_state(call: ServiceCall) -> None:
        for chore in _chores_for_call(hass, call):
            await chore.async_refresh(force_state=True)

    async def handle_add_date(call: ServiceCall) -> None:
        for chore in _chores_for_call(hass, call):
            await chore.add_date(call.data[const.CONF_DATE])

    async def handle_remove_date(call: ServiceCall) -> None:
        for chore in _chores_for_call(hass, call):
            await chore.remove_date(call.data.get(const.CONF_DATE))

    async def handle_offset_date(call: ServiceCall) -> None:
        for chore in _chores_for_call(hass, call):
            await chore.offset_date(
                call.data[const.CONF_OFFSET], call.data.get(const.CONF_DATE)
            )

    for name, handler, schema in (
        ("complete", handle_complete, COMPLETE_NOW_SCHEMA),
        ("update_state", handle_update_state, UPDATE_STATE_SCHEMA),
        ("add_date", handle_add_date, ADD_DATE_SCHEMA),
        ("remove_date", handle_remove_date, REMOVE_DATE_SCHEMA),
        ("offset_date", handle_offset_date, OFFSET_DATE_SCHEMA),
    ):
        hass.services.async_register(const.DOMAIN, name, handler, schema=schema)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a chore from a config entry."""
    _domain_data(hass)
    LOGGER.debug(
        "Setting up %s (%s)", entry.title, entry.options.get(const.CONF_FREQUENCY)
    )
    _async_remove_old_calendar(hass)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a chore."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


@callback
def _async_remove_old_calendar(hass: HomeAssistant) -> None:
    """Remove the calendar entity of earlier versions from the entity registry."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "calendar", const.DOMAIN, f"{const.DOMAIN}_calendar"
    )
    if entity_id is not None:
        LOGGER.info("Removing the no longer supported chore calendar %s", entity_id)
        registry.async_remove(entity_id)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old entries. All released versions share the same format."""
    if entry.version > const.CONFIG_VERSION:
        return False
    if entry.version < const.CONFIG_VERSION:
        hass.config_entries.async_update_entry(entry, version=const.CONFIG_VERSION)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the chore after its options were changed."""
    await hass.config_entries.async_reload(entry.entry_id)
