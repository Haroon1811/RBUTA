from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class MarketSample(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str = Field(pattern=r"^DEMO$")
    price_inr: float = Field(gt=0, le=1_000_000)
    currency: str = Field(pattern=r"^INR$")
    as_of: date
    source: str = Field(min_length=1)
    mode: str = Field(default="sample", pattern=r"^sample$")
    synthetic: bool = True
    corporate_action_adjusted: bool = True


MARKET_SAMPLE = MarketSample(
    symbol="DEMO",
    price_inr=100.0,
    currency="INR",
    as_of=date(2025, 1, 1),
    source="Rbuta synthetic training fixture (services/api/data.py)",
)