import pytest

from services.api.calculator import (
    capital_gains_tax_estimate,
    goal_required_sip,
    inflation_future_cost,
    inflation_adjusted_value,
    lump_sum_future_value,
    retirement_corpus_target,
    sip_future_value,
)


def test_sip_zero_rate_equals_contributions() -> None:
    assert sip_future_value(1000, 0, 12) == 12000


def test_sip_positive_rate_is_deterministic() -> None:
    assert sip_future_value(1000, 12, 12) == 12682.50


def test_lump_sum_and_goal_calculators_handle_zero_and_positive_rates() -> None:
    assert lump_sum_future_value(100, 10, 1) == 110
    assert goal_required_sip(12000, 0, 12) == 1000
    assert goal_required_sip(12000, 12, 12) > 0


def test_inflation_retirement_and_tax_calculators_are_deterministic() -> None:
    assert inflation_adjusted_value(100, 10, 1) == 90.91
    assert inflation_future_cost(100000, 6, 10) == 179084.77
    assert retirement_corpus_target(1000, 0, 1, 0, 0) == 12000
    assert capital_gains_tax_estimate(1000, 10, 100) == 90


def test_goal_calculator_rejects_positive_goal_with_zero_months() -> None:
    with pytest.raises(ValueError, match="at least one month"):
        goal_required_sip(1, 0, 0)


@pytest.mark.parametrize(
    ("amount", "rate", "months"),
    [(-1, 5, 12), (100, -1, 12), (100, 101, 12), (100, 5, 1201)],
)
def test_sip_rejects_out_of_bounds_inputs(amount: float, rate: float, months: int) -> None:
    with pytest.raises(ValueError):
        sip_future_value(amount, rate, months)