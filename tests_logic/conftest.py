"""Lightweight stand-ins for Home Assistant, so the scheduling logic can be
tested without installing Home Assistant.

Run with:  python -m pytest -c /dev/null tests_logic
"""

from __future__ import annotations

import sys
import types
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

TZ = ZoneInfo("Europe/Berlin")


def _module(name: str, **attrs) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


class _Invalid(Exception):
    pass


class _Anything:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return self

    def __getattr__(self, name):
        return _Anything()


def _install_stubs() -> None:
    if "homeassistant" in sys.modules:
        return
    _module("voluptuous", Invalid=_Invalid, Schema=_Anything, Required=_Anything,
            Optional=_Anything, All=_Anything, Coerce=_Anything, Range=_Anything,
            In=_Anything)
    _module("homeassistant")
    _module("homeassistant.util")

    def _now():
        return datetime.now(TZ)

    def _as_local(value):
        return value.astimezone(TZ)

    _module("homeassistant.util.dt", now=_now, as_local=_as_local)
    _module(
        "homeassistant.const",
        ATTR_DEVICE_CLASS="device_class",
        ATTR_HIDDEN="hidden",
        ATTR_UNIT_OF_MEASUREMENT="unit_of_measurement",
        CONF_NAME="name",
        CONF_ENTITY_ID="entity_id",
        WEEKDAYS=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
        Platform=types.SimpleNamespace(SENSOR="sensor"),
    )
    _module("homeassistant.core", callback=lambda f: f, HomeAssistant=object,
            ServiceCall=object)
    _module("homeassistant.exceptions", HomeAssistantError=Exception)
    _module("homeassistant.config_entries", ConfigEntry=object,
            ConfigEntryState=types.SimpleNamespace(LOADED="loaded"))
    _module("homeassistant.helpers")
    _module("homeassistant.helpers.config_validation",
            config_entry_only_config_schema=lambda d: None,
            ensure_list=None, entity_id=None, datetime=None, date=None)
    _module("homeassistant.helpers.selector", SelectOptionDict=dict,
            **{n: _Anything() for n in (
                "SelectSelector", "SelectSelectorConfig", "SelectSelectorMode",
                "NumberSelector", "NumberSelectorConfig", "NumberSelectorMode",
                "BooleanSelector", "DateSelector", "TextSelector", "IconSelector")})

    class SchemaFlowError(Exception):
        pass

    class SchemaFlowFormStep:
        def __init__(self, schema=None, validate_user_input=None, next_step=None):
            self.schema = schema
            self.validate_user_input = validate_user_input
            self.next_step = next_step

    class _Handler:
        def __init_subclass__(cls, **kwargs):
            pass

    _module("homeassistant.helpers.schema_config_entry_flow",
            SchemaConfigFlowHandler=_Handler, SchemaOptionsFlowHandler=_Handler,
            SchemaFlowError=SchemaFlowError, SchemaFlowFormStep=SchemaFlowFormStep,
            SchemaFlowMenuStep=object)
    _module("homeassistant.helpers.event",
            async_track_time_change=lambda *a, **k: (lambda: None))

    class RestoreEntity:
        hass = None
        entity_id = "sensor.test"

        @property
        def name(self):
            return self._attr_name

        @property
        def state(self):
            return self._attr_state

        @property
        def icon(self):
            return self._attr_icon

    _module("homeassistant.helpers.restore_state", RestoreEntity=RestoreEntity)
    _module("homeassistant.helpers.entity_registry", async_get=lambda hass: None)
    _module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
    for name in ("homeassistant", "homeassistant.util", "homeassistant.helpers"):
        sys.modules[name].__path__ = []


_install_stubs()


class FakeEntry:
    """Minimal config entry."""

    def __init__(self, options: dict, title: str = "Test chore"):
        self.options = options
        self.title = title
        self.data = {}
        self.entry_id = "entry1"


class Clock:
    """Controls helpers.now()."""

    def __init__(self, monkeypatch):
        from custom_components.chore_helper import helpers

        self.value = datetime(2025, 1, 1, 12, 0, tzinfo=TZ)
        monkeypatch.setattr(helpers, "now", lambda: self.value)

    def set(self, day: date, hour: int = 12, minute: int = 0) -> None:
        self.value = datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


@pytest.fixture
def make_chore():
    from custom_components.chore_helper.sensor import FREQUENCY_CLASSES

    def _make(**options):
        options.setdefault("forecast_dates", 10)
        chore = FREQUENCY_CLASSES[options["frequency"]](FakeEntry(options))
        return chore

    return _make


def refresh(chore) -> None:
    """Recalculate without Home Assistant."""
    chore._load_due_dates()
    chore.update_state()


def complete(chore, when: datetime) -> None:
    chore.last_completed = when
    refresh(chore)
