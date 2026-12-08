"""Tests for page routing and validation of the setup dialog."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.chore_helper import config_flow as cf


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    ("frequency", "step"),
    [
        ("every-n-days", "detail_days"),
        ("after-n-weeks", "detail_weeks"),
        ("every-n-months", "detail_months"),
        ("after-n-years", "detail_years"),
        ("blank", None),
    ],
)
def test_page_order(frequency, step):
    assert run(cf.next_after_general({"frequency": frequency})) == step


def test_advanced_page_only_when_asked():
    assert run(cf.next_after_detail({"advanced_settings": False})) is None
    assert run(cf.next_after_detail({"advanced_settings": True})) == "advanced"
    assert run(cf.next_after_general({"frequency": "blank", "advanced_settings": True})) == "advanced"


def test_both_steps_exist_in_both_flows():
    for flow, first in ((cf.CONFIG_FLOW, "user"), (cf.OPTIONS_FLOW, "init")):
        assert set(flow) == {first, "detail_days", "detail_weeks", "detail_months", "detail_years", "advanced"}


def test_day_and_weekday_rejected():
    with pytest.raises(Exception, match="day_or_weekday"):
        run(cf._validate_config(None, {"day_of_month": 15.0, "chore_day": "tue"}))


def test_numbers_become_int_and_advanced_unticked():
    data = run(cf._validate_advanced(None, {"forecast_dates": 5.0, "advanced_settings": True}))
    assert data == {"forecast_dates": 5, "advanced_settings": False}
    data = run(cf._validate_config(None, {"period": 2.0, "chore_day": "0", "day_of_month": 0}))
    assert data == {"period": 2, "chore_day": None, "day_of_month": None}


@pytest.mark.parametrize(
    "frequency",
    ["every-n-days", "every-n-weeks", "after-n-months", "every-n-years"],
)
def test_schemas_build(frequency):
    class Handler:
        options = {"frequency": frequency, "name": "x"}

    for builder in (
        cf.general_config_schema,
        cf.general_options_schema,
        cf.detail_config_schema,
        cf.advanced_schema,
    ):
        run(builder(Handler()))
