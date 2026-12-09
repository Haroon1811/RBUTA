from datetime import date

import pytest

from services.api.corporate_actions import (
    CorporateAction,
    CorporateActionKind,
    backward_adjustment_factor,
)
from services.api.history import SAMPLE_CORPORATE_ACTIONS, sample_history


def test_actions_adjust_only_observations_before_ex_date() -> None:
    split = CorporateAction(date(2020, 1, 1), CorporateActionKind.SPLIT, ratio=2.0)

    assert backward_adjustment_factor(date(2019, 12, 31), [split]) == 0.5
    assert backward_adjustment_factor(date(2020, 1, 1), [split]) == 1.0


def test_dividends_require_a_valid_reference_price() -> None:
    dividend = CorporateAction(
        date(2020, 1, 1),
        CorporateActionKind.DIVIDEND,
        cash_amount=5.0,
        reference_price=100.0,
    )
    assert backward_adjustment_factor(date(2019, 1, 1), [dividend]) == pytest.approx(0.95)

    invalid = CorporateAction(
        date(2020, 1, 1),
        CorporateActionKind.DIVIDEND,
        cash_amount=100.0,
        reference_price=100.0,
    )
    with pytest.raises(ValueError):
        backward_adjustment_factor(date(2019, 1, 1), [invalid])


def test_sample_history_covers_twenty_years_and_preserves_raw_prices() -> None:
    bars = sample_history()

    assert len(bars) == 240
    assert bars[0].date == date(2005, 1, 31)
    assert bars[-1].date == date(2024, 12, 31)
    assert bars[0].raw_close != bars[0].adjusted_close
    assert bars[-1].raw_close == bars[-1].adjusted_close
    assert SAMPLE_CORPORATE_ACTIONS