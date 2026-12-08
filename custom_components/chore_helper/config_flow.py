"""Adds config flow for Chore Helper."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

import voluptuous as vol
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaFlowMenuStep,
    SchemaOptionsFlowHandler,
)

from . import const, helpers


async def _validate_config(
    _: SchemaConfigFlowHandler | SchemaOptionsFlowHandler, data: Any
) -> Any:
    """Validate config."""
    # Number selectors return floats; months/years with a float period used to
    # make the date calculation fail silently ("no due date").
    for key in (
        const.CONF_PERIOD,
        const.CONF_FIRST_WEEK,
        const.CONF_DAY_OF_MONTH,
        const.CONF_FORECAST_DATES,
        const.CONF_DUE_DATE_OFFSET,
    ):
        if key in data and data[key] is not None:
            data[key] = helpers.to_int(data[key])

    if const.CONF_DAY_OF_MONTH in data and (
        data[const.CONF_DAY_OF_MONTH] is None or data[const.CONF_DAY_OF_MONTH] < 1
    ):
        data[const.CONF_DAY_OF_MONTH] = None

    if const.CONF_DATE in data:
        if data[const.CONF_DATE] in (None, "0", "0/0", ""):
            data[const.CONF_DATE] = None
        else:
            try:
                data[const.CONF_DATE] = helpers.month_day_text(data[const.CONF_DATE])
            except vol.Invalid as exc:
                raise SchemaFlowError("month_day") from exc

    if (
        const.CONF_WEEKDAY_ORDER_NUMBER in data
        and helpers.to_int(data[const.CONF_WEEKDAY_ORDER_NUMBER], 0) == 0
    ):
        data[const.CONF_WEEKDAY_ORDER_NUMBER] = None

    if const.CONF_CHORE_DAY in data and data[const.CONF_CHORE_DAY] == "0":
        data[const.CONF_CHORE_DAY] = None

    # Monthly: either a fixed day of the month or an nth weekday, not both.
    if data.get(const.CONF_DAY_OF_MONTH) and data.get(const.CONF_CHORE_DAY):
        raise SchemaFlowError("day_or_weekday")
    return data


async def _validate_advanced(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler, data: Any
) -> Any:
    """Validate the advanced page and untick "show advanced" for next time."""
    data = await _validate_config(handler, data)
    data[const.CONF_ADVANCED] = False
    return data


def required(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Required:
    """Return vol.Required."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Required(key)
    return vol.Required(key, description={"suggested_value": suggested_value})


def optional(
    key: str, options: dict[str, Any], default: Any | None = None
) -> vol.Optional:
    """Return vol.Optional."""
    if isinstance(options, dict) and key in options:
        suggested_value = options[key]
    elif default is not None:
        suggested_value = default
    else:
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": suggested_value})


UNIT_STEPS = {
    **dict.fromkeys(const.DAILY_FREQUENCY, "detail_days"),
    **dict.fromkeys(const.WEEKLY_FREQUENCY, "detail_weeks"),
    **dict.fromkeys(const.MONTHLY_FREQUENCY, "detail_months"),
    **dict.fromkeys(const.YEARLY_FREQUENCY, "detail_years"),
}


def _number(min_value: int, max_value: int) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_value, max=max_value, step=1, mode=selector.NumberSelectorMode.BOX
        )
    )


def _select(options: list, translation_key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=translation_key,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _frequency_fields(options: dict[str, Any]) -> dict:
    return {
        required(
            const.CONF_FREQUENCY, options, const.DEFAULT_FREQUENCY
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=const.FREQUENCY_OPTIONS,
                translation_key="frequency",
                mode=selector.SelectSelectorMode.LIST,
            )
        ),
        # Not pre-filled: the extra page is only shown when asked for.
        vol.Optional(const.CONF_ADVANCED, default=False): selector.BooleanSelector(),
    }


async def general_config_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Page 1 when creating a chore: name and kind of rhythm."""
    schema = {required(CONF_NAME, handler.options): selector.TextSelector()}
    schema.update(_frequency_fields(handler.options))
    return vol.Schema(schema)


async def general_options_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Page 1 when editing a chore."""
    return vol.Schema(_frequency_fields(handler.options))


def _season_fields(options: dict[str, Any]) -> dict:
    return {
        optional(const.CONF_FIRST_MONTH, options, const.DEFAULT_FIRST_MONTH): _select(
            const.MONTH_OPTIONS, "month"
        ),
        optional(const.CONF_LAST_MONTH, options, const.DEFAULT_LAST_MONTH): _select(
            const.MONTH_OPTIONS, "month"
        ),
    }


def _start_date_field(options: dict[str, Any]) -> dict:
    return {
        required(
            const.CONF_START_DATE, options, helpers.now().date().isoformat()
        ): selector.DateSelector()
    }


async def detail_config_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Page 2: only the fields that belong to the chosen rhythm."""
    options = handler.options
    frequency = options[const.CONF_FREQUENCY]
    schema: dict[vol.Optional | vol.Required, Any] = {
        required(const.CONF_PERIOD, options, const.DEFAULT_PERIOD): _number(1, 1000)
    }

    if frequency in const.WEEKLY_FREQUENCY:
        schema[optional(const.CONF_CHORE_DAY, options)] = _select(
            const.WEEKDAY_OPTIONS, "weekday"
        )
    elif frequency in const.MONTHLY_FREQUENCY:
        schema[optional(const.CONF_DAY_OF_MONTH, options)] = _number(0, 31)
        schema[optional(const.CONF_WEEKDAY_ORDER_NUMBER, options)] = _select(
            const.ORDER_OPTIONS, "order"
        )
        schema[optional(const.CONF_CHORE_DAY, options)] = _select(
            const.WEEKDAY_OPTIONS, "weekday"
        )
        schema[optional(const.CONF_FORCE_WEEK_NUMBERS, options, False)] = (
            selector.BooleanSelector()
        )
        schema[optional(const.CONF_DUE_DATE_OFFSET, options, 0)] = (
            selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=-7, max=7, step=1, mode=selector.NumberSelectorMode.SLIDER
                )
            )
        )
    elif frequency in const.YEARLY_FREQUENCY:
        schema[optional(const.CONF_DATE, options)] = selector.TextSelector()

    schema.update(_start_date_field(options))
    if frequency not in const.YEARLY_FREQUENCY:
        schema.update(_season_fields(options))
    return vol.Schema(schema)


async def advanced_schema(
    handler: SchemaConfigFlowHandler | SchemaOptionsFlowHandler,
) -> vol.Schema:
    """Build the optional page 3: icons, forecast and manual updates."""
    options = handler.options
    return vol.Schema(
        {
            optional(
                const.CONF_ICON_NORMAL, options, const.DEFAULT_ICON_NORMAL
            ): selector.IconSelector(),
            optional(
                const.CONF_ICON_TOMORROW, options, const.DEFAULT_ICON_TOMORROW
            ): selector.IconSelector(),
            optional(
                const.CONF_ICON_TODAY, options, const.DEFAULT_ICON_TODAY
            ): selector.IconSelector(),
            optional(
                const.CONF_ICON_OVERDUE, options, const.DEFAULT_ICON_OVERDUE
            ): selector.IconSelector(),
            optional(
                const.CONF_FORECAST_DATES, options, const.DEFAULT_FORECAST_DATES
            ): _number(0, 100),
            optional(const.CONF_MANUAL, options, False): selector.BooleanSelector(),
        }
    )


async def next_after_general(options: dict[str, Any]) -> str | None:
    """Go to the page for the chosen rhythm (manual chores have none)."""
    step = UNIT_STEPS.get(options.get(const.CONF_FREQUENCY))
    if step is not None:
        return step
    return await next_after_detail(options)


async def next_after_detail(options: dict[str, Any]) -> str | None:
    """Show the advanced page only when asked for."""
    return "advanced" if options.get(const.CONF_ADVANCED) else None


def _flow(first_step: str, first_schema: Any) -> dict[str, SchemaFlowFormStep]:
    detail = SchemaFlowFormStep(
        detail_config_schema,
        validate_user_input=_validate_config,
        next_step=next_after_detail,
    )
    return {
        first_step: SchemaFlowFormStep(first_schema, next_step=next_after_general),
        "detail_days": detail,
        "detail_weeks": detail,
        "detail_months": detail,
        "detail_years": detail,
        "advanced": SchemaFlowFormStep(
            advanced_schema, validate_user_input=_validate_advanced
        ),
    }


CONFIG_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = _flow(
    "user", general_config_schema
)
OPTIONS_FLOW: dict[str, SchemaFlowFormStep | SchemaFlowMenuStep] = _flow(
    "init", general_options_schema
)


# mypy: ignore-errors
class ChoreHelperConfigFlowHandler(SchemaConfigFlowHandler, domain=const.DOMAIN):
    """Handle a config or options flow for Chore Helper."""

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW
    VERSION = const.CONFIG_VERSION

    @callback
    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return config entry title.

        The options parameter contains config entry options, which is the union of user
        input from the config flow steps.
        """
        return cast(str, options["name"]) if "name" in options else ""
