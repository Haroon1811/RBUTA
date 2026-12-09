from calendar import monthrange
from dataclasses import asdict, dataclass
from datetime import date
from math import sin

from services.api.corporate_actions import (
    CorporateAction,
    CorporateActionKind,
    backward_adjustment_factor,
)

HISTORY_SOURCE = "Rbuta synthetic monthly history fixture (services/api/history.py)"
HISTORY_AS_OF = date(2025, 1, 1)


@dataclass(frozen=True)
class HistoryBar:
    date: date
    raw_open: float
    raw_high: float
    raw_low: float
    raw_close: float
    adjusted_open: float
    adjusted_high: float
    adjusted_low: float
    adjusted_close: float
    source: str = HISTORY_SOURCE
    mode: str = "sample"
    as_of: date = HISTORY_AS_OF


SAMPLE_CORPORATE_ACTIONS = (
    CorporateAction(date(2012, 1, 31), CorporateActionKind.SPLIT, ratio=2.0),
    CorporateAction(
        date(2017, 1, 31),
        CorporateActionKind.DIVIDEND,
        cash_amount=2.0,
        reference_price=80.0,
    ),
    CorporateAction(date(2021, 1, 31), CorporateActionKind.BONUS, ratio=1.5),
    CorporateAction(date(2023, 1, 31), CorporateActionKind.MERGER, ratio=0.8),
)


def _month_ends(start_year: int, end_year: int) -> list[date]:
    return [
        date(year, month, monthrange(year, month)[1])
        for year in range(start_year, end_year + 1)
        for month in range(1, 13)
    ]


def sample_history() -> list[HistoryBar]:
    bars: list[HistoryBar] = []
    for index, observation_date in enumerate(_month_ends(2005, 2024)):
        raw_close = 100.0 + index * 1.25 + 8.0 * sin(index / 8.0) + 3.0 * sin(index / 2.7)
        raw_open = raw_close * (1.0 + 0.004 * sin(index))
        raw_high = max(raw_open, raw_close) * 1.02
        raw_low = min(raw_open, raw_close) * 0.98
        factor = backward_adjustment_factor(observation_date, SAMPLE_CORPORATE_ACTIONS)
        bars.append(
            HistoryBar(
                date=observation_date,
                raw_open=round(raw_open, 4),
                raw_high=round(raw_high, 4),
                raw_low=round(raw_low, 4),
                raw_close=round(raw_close, 4),
                adjusted_open=round(raw_open * factor, 4),
                adjusted_high=round(raw_high * factor, 4),
                adjusted_low=round(raw_low * factor, 4),
                adjusted_close=round(raw_close * factor, 4),
            )
        )
    return bars


def validate_history(bars: list[HistoryBar]) -> list[str]:
    issues: list[str] = []
    if not bars:
        return ["empty_history"]

    dates = [bar.date for bar in bars]
    if len(set(dates)) != len(dates):
        issues.append("duplicate_dates")
    if dates != sorted(dates):
        issues.append("out_of_order")

    for index, bar in enumerate(bars):
        raw_prices = (bar.raw_open, bar.raw_high, bar.raw_low, bar.raw_close)
        adjusted_prices = (bar.adjusted_open, bar.adjusted_high, bar.adjusted_low, bar.adjusted_close)
        if min(raw_prices + adjusted_prices) <= 0:
            issues.append("non_positive_price")
            break
        if not (bar.raw_low <= bar.raw_open <= bar.raw_high and bar.raw_low <= bar.raw_close <= bar.raw_high):
            issues.append("invalid_raw_ohlc")
            break
        if not (
            bar.adjusted_low <= bar.adjusted_open <= bar.adjusted_high
            and bar.adjusted_low <= bar.adjusted_close <= bar.adjusted_high
        ):
            issues.append("invalid_adjusted_ohlc")
            break
        if bar.date > bar.as_of:
            issues.append("future_observation")
            break
        if index and dates[index - 1] >= bar.date:
            continue
        if index:
            previous = dates[index - 1]
            expected_month = (previous.year + (previous.month == 12), previous.month % 12 + 1)
            if (bar.date.year, bar.date.month) != expected_month:
                issues.append("monthly_gap")
                break
    return issues


def history_response() -> dict[str, object]:
    bars = sample_history()
    quality_issues = validate_history(bars)
    return {
        "symbol": "DEMO",
        "synthetic": True,
        "mode": "sample",
        "source": HISTORY_SOURCE,
        "as_of": HISTORY_AS_OF.isoformat(),
        "data_quality": {"valid": not quality_issues, "issues": quality_issues},
        "corporate_actions": [
            {
                **asdict(action),
                "ex_date": action.ex_date.isoformat(),
                "kind": action.kind.value,
                "source": HISTORY_SOURCE,
                "mode": "sample",
                "as_of": HISTORY_AS_OF.isoformat(),
            }
            for action in SAMPLE_CORPORATE_ACTIONS
        ],
        "bars": [
            {**asdict(bar), "date": bar.date.isoformat(), "as_of": bar.as_of.isoformat()}
            for bar in bars
        ],
    }