import os

from services.api.data import MARKET_SAMPLE
from services.api.integrations import (
    DataMode,
    adapters_for_port,
    select_adapter,
    SourcePort,
)


def configured_market_data_provider() -> SourcePort[object]:
    requested_mode = os.getenv("RBUTA_MARKET_DATA_MODE", DataMode.SAMPLE.value)
    adapters = adapters_for_port(
        "MarketDataProvider",
        real_source="market-data-live",
        fixture=MARKET_SAMPLE,
        fixture_source=MARKET_SAMPLE.source,
        as_of=MARKET_SAMPLE.as_of,
        feature_enabled=os.getenv("RBUTA_LIVE_DATA_ENABLED", "false").lower() == "true",
        license_confirmed=os.getenv("RBUTA_MARKET_DATA_LICENSE_CONFIRMED", "false").lower() == "true",
    )
    return select_adapter(adapters, requested_mode)