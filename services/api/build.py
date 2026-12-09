from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from math import isfinite
from threading import RLock
from typing import Any, Literal

from services.api.history import HISTORY_AS_OF, HISTORY_SOURCE, sample_history

PAPER_SYMBOL = "DEMO"
PAPER_PRICE_INR = 100.0
PAPER_PRICE_AS_OF = "2025-01-01"
PAPER_INITIAL_CASH_INR = 100_000.0
PAPER_CHARGE_PERCENT = 0.1

STARTER_PORTFOLIOS: tuple[dict[str, Any], ...] = (
    {
        "id": "cash-and-bonds",
        "name": "Cash and bonds",
        "description": "A teaching example with a larger fixed-income allocation.",
        "allocations": [
            {"asset_class": "Cash", "weight_percent": 10},
            {"asset_class": "Fixed income", "weight_percent": 70},
            {"asset_class": "Broad equity", "weight_percent": 20},
        ],
    },
    {
        "id": "balanced-mix",
        "name": "Balanced mix",
        "description": "A teaching example split between fixed income and broad equity.",
        "allocations": [
            {"asset_class": "Cash", "weight_percent": 5},
            {"asset_class": "Fixed income", "weight_percent": 45},
            {"asset_class": "Broad equity", "weight_percent": 50},
        ],
    },
    {
        "id": "equity-heavy",
        "name": "Equity-heavy mix",
        "description": "A teaching example with a larger broad-equity allocation.",
        "allocations": [
            {"asset_class": "Cash", "weight_percent": 5},
            {"asset_class": "Fixed income", "weight_percent": 20},
            {"asset_class": "Broad equity", "weight_percent": 75},
        ],
    },
)

CHALLENGES: tuple[dict[str, str], ...] = (
    {
        "id": "risk-checklist",
        "title": "Risk checklist",
        "description": "Write down three risks before comparing two sample portfolios.",
    },
    {
        "id": "costs-first",
        "title": "Costs first",
        "description": "Compare a plan before and after the fee assumptions you choose.",
    },
    {
        "id": "history-is-not-a-promise",
        "title": "History is not a promise",
        "description": "Replay a sample period and note why it cannot predict another period.",
    },
)


def portfolio_templates() -> dict[str, Any]:
    return {
        "portfolios": list(STARTER_PORTFOLIOS),
        "illustrative_only": True,
        "source": "Rbuta-authored educational allocation examples",
        "as_of": "2025-01-01",
        "mode": "sample",
    }


def portfolio_plan(portfolio_id: str, amount: float) -> dict[str, Any]:
    if not isfinite(amount) or amount <= 0 or amount > 1_000_000_000_000:
        raise ValueError("amount must be greater than 0 and no more than 1000000000000.")
    portfolio = next(
        (item for item in STARTER_PORTFOLIOS if item["id"] == portfolio_id), None
    )
    if portfolio is None:
        raise ValueError("Unknown starter portfolio.")

    allocations: list[dict[str, Any]] = []
    assigned = 0.0
    for index, item in enumerate(portfolio["allocations"]):
        target = (
            round(amount - assigned, 2)
            if index == len(portfolio["allocations"]) - 1
            else round(amount * item["weight_percent"] / 100, 2)
        )
        assigned += target
        allocations.append(
            {
                **item,
                "target_amount_inr": target,
            }
        )
    return {
        "portfolio_id": portfolio_id,
        "amount_inr": round(amount, 2),
        "allocations": allocations,
        "illustrative_only": True,
        "source": "Rbuta-authored educational allocation examples",
        "as_of": "2025-01-01",
        "mode": "sample",
    }


def charge_estimate(
    trade_value: float,
    side: Literal["buy", "sell"],
    brokerage_percent: float,
    exchange_percent: float,
    stamp_percent: float,
    transaction_tax_percent: float,
    gst_percent: float,
) -> dict[str, float | str]:
    rates = (
        brokerage_percent,
        exchange_percent,
        stamp_percent,
        transaction_tax_percent,
        gst_percent,
    )
    if not isfinite(trade_value) or trade_value < 0 or trade_value > 1_000_000_000_000:
        raise ValueError("trade_value must be between 0 and 1000000000000.")
    if any(not isfinite(rate) or rate < 0 or rate > 100 for rate in rates):
        raise ValueError("All assumed rates must be between 0 and 100 percent.")
    if side not in {"buy", "sell"}:
        raise ValueError("side must be buy or sell.")

    brokerage = trade_value * brokerage_percent / 100
    exchange = trade_value * exchange_percent / 100
    stamp = trade_value * stamp_percent / 100 if side == "buy" else 0.0
    transaction_tax = trade_value * transaction_tax_percent / 100
    gst = (brokerage + exchange) * gst_percent / 100
    total = brokerage + exchange + stamp + transaction_tax + gst
    return {
        "brokerage_inr": round(brokerage, 2),
        "exchange_inr": round(exchange, 2),
        "stamp_inr": round(stamp, 2),
        "transaction_tax_inr": round(transaction_tax, 2),
        "gst_inr": round(gst, 2),
        "total_inr": round(total, 2),
        "assumption": "User-entered rates for illustration; not broker or tax guidance.",
    }


def history_indicators() -> dict[str, Any]:
    bars = sample_history()
    closes = [bar.adjusted_close for bar in bars]
    latest = closes[-1]
    peak = closes[0]
    max_drawdown = 0.0
    returns: list[float] = []
    for previous, current in zip(closes, closes[1:]):
        returns.append(current / previous - 1)
    for close in closes:
        peak = max(peak, close)
        max_drawdown = min(max_drawdown, close / peak - 1)

    def average(values: list[float]) -> float | None:
        return round(sum(values) / len(values), 2) if values else None

    recent_return = (latest / closes[-13] - 1) * 100 if len(closes) >= 13 else None
    annualized_volatility = None
    if len(returns) > 1:
        mean = sum(returns) / len(returns)
        variance = sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
        annualized_volatility = round((variance * 12) ** 0.5 * 100, 2)

    return {
        "symbol": PAPER_SYMBOL,
        "sample_price_inr": round(latest, 2),
        "sample_price_as_of": HISTORY_AS_OF.isoformat(),
        "moving_average_12m": average(closes[-12:]),
        "moving_average_36m": average(closes[-36:]),
        "rolling_return_12m_percent": round(recent_return, 2) if recent_return is not None else None,
        "maximum_drawdown_percent": round(max_drawdown * 100, 2),
        "annualized_volatility_percent": annualized_volatility,
        "points": [
            {"date": bar.date.isoformat(), "adjusted_close": bar.adjusted_close}
            for bar in bars[-24:]
        ],
        "source": HISTORY_SOURCE,
        "as_of": HISTORY_AS_OF.isoformat(),
        "mode": "sample",
        "synthetic": True,
        "interpretation": "Backward-looking descriptions of a synthetic monthly series; not forecasts.",
    }


def replay_history(
    amount: float,
    start: date,
    end: date,
    strategy: Literal["monthly", "lump_sum"],
) -> dict[str, Any]:
    if not isfinite(amount) or amount <= 0 or amount > 10_000_000:
        raise ValueError("amount must be greater than 0 and no more than 10000000.")
    if start >= end:
        raise ValueError("start must be earlier than end.")
    bars = [bar for bar in sample_history() if start <= bar.date <= end]
    if len(bars) < 2:
        raise ValueError("Choose a date range with at least two monthly sample observations.")

    units = 0.0
    invested = 0.0
    series: list[dict[str, Any]] = []
    for index, bar in enumerate(bars):
        if strategy == "monthly" or index == 0:
            units += amount / bar.adjusted_close
            invested += amount
        series.append(
            {"date": bar.date.isoformat(), "value_inr": round(units * bar.adjusted_close, 2)}
        )

    ending_value = series[-1]["value_inr"]
    return {
        "strategy": strategy,
        "invested_inr": round(invested, 2),
        "ending_value_inr": round(ending_value, 2),
        "change_inr": round(ending_value - invested, 2),
        "observations": len(bars),
        "start": bars[0].date.isoformat(),
        "end": bars[-1].date.isoformat(),
        "series": series,
        "source": HISTORY_SOURCE,
        "as_of": HISTORY_AS_OF.isoformat(),
        "mode": "sample",
        "synthetic": True,
        "limitations": "Synthetic monthly history; excludes costs, taxes, tracking error, and investability constraints. Past sample results do not predict future results.",
    }


class BuildRepository:
    def __init__(self, path: str = ":memory:") -> None:
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS paper_accounts (
                account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
                cash_inr REAL NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
                symbol TEXT NOT NULL CHECK (symbol = 'DEMO'),
                quantity REAL NOT NULL,
                price_inr REAL NOT NULL,
                charge_inr REAL NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS paper_trades_account_id
                ON paper_trades(account_id, id DESC);
            CREATE TABLE IF NOT EXISTS build_challenges (
                account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                challenge_id TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                PRIMARY KEY (account_id, challenge_id)
            );
            """
        )
        self._connection.commit()
        self._lock = RLock()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def health_check(self) -> bool:
        with self._lock:
            return self._connection.execute("SELECT 1").fetchone()[0] == 1

    def paper_account(self, account_id: str) -> dict[str, Any]:
        with self._lock, self._connection:
            self._ensure_paper_account(account_id)
            return self._paper_account_response(account_id)

    def place_paper_order(
        self, account_id: str, side: Literal["buy", "sell"], quantity: float
    ) -> dict[str, Any]:
        if not isfinite(quantity) or quantity <= 0 or quantity > 10_000:
            raise ValueError("quantity must be greater than 0 and no more than 10000.")
        if side not in {"buy", "sell"}:
            raise ValueError("side must be buy or sell.")
        trade_value = round(quantity * PAPER_PRICE_INR, 2)
        charge = round(trade_value * PAPER_CHARGE_PERCENT / 100, 2)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._lock, self._connection:
            self._ensure_paper_account(account_id)
            row = self._connection.execute(
                "SELECT cash_inr FROM paper_accounts WHERE account_id = ?", (account_id,)
            ).fetchone()
            cash = float(row["cash_inr"])
            held = self._held_quantity(account_id)
            if side == "buy":
                debit = trade_value + charge
                if debit > cash:
                    raise ValueError("Insufficient virtual cash for this sample order.")
                cash -= debit
            else:
                if quantity > held + 1e-8:
                    raise ValueError("The paper account does not hold that many DEMO units.")
                cash += trade_value - charge

            self._connection.execute(
                "UPDATE paper_accounts SET cash_inr = ?, updated_at = ? WHERE account_id = ?",
                (round(cash, 2), now, account_id),
            )
            self._connection.execute(
                """INSERT INTO paper_trades
                   (account_id, side, symbol, quantity, price_inr, charge_inr, created_at)
                   VALUES (?, ?, 'DEMO', ?, ?, ?, ?)""",
                (account_id, side, quantity, PAPER_PRICE_INR, charge, now),
            )
            return self._paper_account_response(account_id)

    def challenges(self, account_id: str) -> dict[str, Any]:
        with self._lock, self._connection:
            completed = {
                row["challenge_id"]
                for row in self._connection.execute(
                    "SELECT challenge_id FROM build_challenges WHERE account_id = ?",
                    (account_id,),
                ).fetchall()
            }
        return {
            "challenges": [
                {**challenge, "completed": challenge["id"] in completed}
                for challenge in CHALLENGES
            ],
            "source": "Rbuta-authored educational exercises",
            "as_of": "2025-01-01",
            "source": "Rbuta-authored educational exercises",
            "as_of": "2025-01-01",
            "mode": "sample",
            "leaderboard": "unavailable",
            "leaderboard_reason": "No public ranking is used; completion is private to this account.",
        }

    def export_account(self, account_id: str) -> dict[str, Any]:
        with self._lock:
            paper = self._connection.execute(
                "SELECT cash_inr, updated_at FROM paper_accounts WHERE account_id = ?",
                (account_id,),
            ).fetchone()
            trades = self._connection.execute(
                """SELECT side, symbol, quantity, price_inr, charge_inr, created_at
                   FROM paper_trades WHERE account_id = ? ORDER BY id""",
                (account_id,),
            ).fetchall()
            challenges = self._connection.execute(
                """SELECT challenge_id, completed_at FROM build_challenges
                   WHERE account_id = ? ORDER BY completed_at""",
                (account_id,),
            ).fetchall()
        return {
            "paper_account": dict(paper) if paper else None,
            "paper_trades": [dict(trade) for trade in trades],
            "build_challenges": [dict(challenge) for challenge in challenges],
            "paper_mode": "sample; virtual funds only",
        }

    def complete_challenge(self, account_id: str, challenge_id: str) -> dict[str, Any]:
        if challenge_id not in {challenge["id"] for challenge in CHALLENGES}:
            raise ValueError("Unknown challenge.")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock, self._connection:
            self._connection.execute(
                """INSERT INTO build_challenges (account_id, challenge_id, completed_at)
                   VALUES (?, ?, ?) ON CONFLICT(account_id, challenge_id) DO NOTHING""",
                (account_id, challenge_id, now),
            )
        return self.challenges(account_id)

    def _ensure_paper_account(self, account_id: str) -> None:
        self._connection.execute(
            """INSERT INTO paper_accounts (account_id, cash_inr, updated_at)
               VALUES (?, ?, ?) ON CONFLICT(account_id) DO NOTHING""",
            (
                account_id,
                PAPER_INITIAL_CASH_INR,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )

    def _held_quantity(self, account_id: str) -> float:
        result = self._connection.execute(
            """SELECT COALESCE(SUM(CASE WHEN side = 'buy' THEN quantity ELSE -quantity END), 0)
               FROM paper_trades WHERE account_id = ?""",
            (account_id,),
        ).fetchone()[0]
        return max(0.0, float(result))

    def _paper_account_response(self, account_id: str) -> dict[str, Any]:
        cash_row = self._connection.execute(
            "SELECT cash_inr FROM paper_accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        quantity = self._held_quantity(account_id)
        trades = self._connection.execute(
            """SELECT id, side, symbol, quantity, price_inr, charge_inr, created_at
               FROM paper_trades WHERE account_id = ? ORDER BY id DESC LIMIT 50""",
            (account_id,),
        ).fetchall()
        market_value = round(quantity * PAPER_PRICE_INR, 2)
        cash = round(float(cash_row["cash_inr"]), 2)
        return {
            "cash_inr": cash,
            "virtual_balance_inr": round(cash + market_value, 2),
            "holdings": [
                {
                    "symbol": PAPER_SYMBOL,
                    "quantity": round(quantity, 4),
                    "sample_price_inr": PAPER_PRICE_INR,
                    "market_value_inr": market_value,
                }
            ] if quantity else [],
            "trades": [dict(trade) for trade in trades],
            "initial_virtual_cash_inr": PAPER_INITIAL_CASH_INR,
            "charge_assumption": f"{PAPER_CHARGE_PERCENT}% per simulated order; illustrative only.",
            "symbol_source": "Fictional DEMO fixture; not a listed security or a current quote.",
            "as_of": PAPER_PRICE_AS_OF,
            "mode": "sample",
            "real_money": False,
        }