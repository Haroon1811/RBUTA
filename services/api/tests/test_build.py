import sqlite3
from datetime import date

import pytest

from services.api.build import (
    BuildRepository,
    charge_estimate,
    history_indicators,
    portfolio_plan,
    portfolio_templates,
    replay_history,
)


@pytest.fixture
def build_repository(tmp_path) -> BuildRepository:
    database = tmp_path / "build.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY)")
    connection.executemany("INSERT INTO accounts (id) VALUES (?)", [("learner-a",), ("learner-b",)])
    connection.commit()
    connection.close()
    repository = BuildRepository(str(database))
    yield repository
    repository.close()


def test_paper_trades_use_virtual_funds_and_are_account_scoped(build_repository: BuildRepository) -> None:
    initial = build_repository.paper_account("learner-a")
    assert initial["cash_inr"] == 100000
    assert initial["real_money"] is False
    assert initial["mode"] == "sample"

    bought = build_repository.place_paper_order("learner-a", "buy", 2)
    assert bought["cash_inr"] == 99799.8
    assert bought["holdings"][0]["quantity"] == 2
    assert bought["trades"][0]["price_inr"] == 100

    other_account = build_repository.paper_account("learner-b")
    assert other_account["cash_inr"] == 100000
    assert other_account["holdings"] == []


def test_paper_ledger_rejects_overselling(build_repository: BuildRepository) -> None:
    with pytest.raises(ValueError, match="does not hold"):
        build_repository.place_paper_order("learner-a", "sell", 1)


def test_challenge_completion_is_private_and_idempotent(build_repository: BuildRepository) -> None:
    completed = build_repository.complete_challenge("learner-a", "risk-checklist")
    assert completed["challenges"][0]["completed"] is True
    assert completed["leaderboard"] == "unavailable"
    assert build_repository.challenges("learner-b")["challenges"][0]["completed"] is False
    assert build_repository.complete_challenge("learner-a", "risk-checklist")["challenges"][0]["completed"] is True


def test_sample_portfolios_and_indicators_are_labeled() -> None:
    portfolios = portfolio_templates()
    assert portfolios["mode"] == "sample"
    assert portfolios["source"] and portfolios["as_of"]
    assert all(sum(item["weight_percent"] for item in portfolio["allocations"]) == 100 for portfolio in portfolios["portfolios"])

    indicators = history_indicators()
    assert indicators["synthetic"] is True
    assert indicators["mode"] == "sample"
    assert indicators["as_of"] == "2025-01-01"
    assert len(indicators["points"]) == 24


def test_portfolio_plan_conserves_the_entered_budget() -> None:
    plan = portfolio_plan("balanced-mix", 100000)
    assert sum(item["target_amount_inr"] for item in plan["allocations"]) == 100000
    assert plan["illustrative_only"] is True
    assert plan["mode"] == "sample"


def test_historical_replay_is_bounded_and_provenanced() -> None:
    replay = replay_history(1000, date(2005, 1, 1), date(2005, 12, 31), "monthly")
    assert replay["observations"] == 12
    assert replay["invested_inr"] == 12000
    assert replay["synthetic"] is True
    assert replay["mode"] == "sample"

    with pytest.raises(ValueError, match="at least two"):
        replay_history(1000, date(2005, 1, 1), date(2005, 1, 31), "lump_sum")


def test_charge_estimate_applies_buy_stamp_assumption_only() -> None:
    buy = charge_estimate(10000, "buy", 0.1, 0.01, 0.02, 0.1, 18)
    sell = charge_estimate(10000, "sell", 0.1, 0.01, 0.02, 0.1, 18)
    assert buy["stamp_inr"] == 2
    assert sell["stamp_inr"] == 0
    assert buy["total_inr"] > sell["total_inr"]
