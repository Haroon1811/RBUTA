from dataclasses import replace

from services.api.history import sample_history, validate_history


def test_generated_history_passes_quality_checks() -> None:
    assert validate_history(sample_history()) == []


def test_quality_checks_detect_duplicates_and_invalid_ohlc() -> None:
    bars = sample_history()[:2]
    duplicate = replace(bars[1], date=bars[0].date)
    invalid_ohlc = replace(bars[1], raw_low=bars[1].raw_high + 1)

    assert "duplicate_dates" in validate_history([bars[0], duplicate])
    assert "invalid_raw_ohlc" in validate_history([bars[0], invalid_ohlc])