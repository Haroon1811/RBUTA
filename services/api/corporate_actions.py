from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Iterable


class CorporateActionKind(StrEnum):
    SPLIT = "split"
    BONUS = "bonus"
    DIVIDEND = "dividend"
    MERGER = "merger"


@dataclass(frozen=True)
class CorporateAction:
    ex_date: date
    kind: CorporateActionKind
    ratio: float = 1.0
    cash_amount: float = 0.0
    reference_price: float | None = None


def backward_adjustment_factor(
    observation_date: date,
    actions: Iterable[CorporateAction],
) -> float:
    factor = 1.0
    for action in actions:
        if observation_date >= action.ex_date:
            continue
        if action.kind in {
            CorporateActionKind.SPLIT,
            CorporateActionKind.BONUS,
            CorporateActionKind.MERGER,
        }:
            if action.ratio <= 0:
                raise ValueError("Corporate-action ratio must be positive.")
            factor /= action.ratio
        elif action.kind is CorporateActionKind.DIVIDEND:
            reference = action.reference_price
            if reference is None or reference <= action.cash_amount or action.cash_amount < 0:
                raise ValueError("Dividend adjustment requires a valid reference price and cash amount.")
            factor *= (reference - action.cash_amount) / reference
    return factor