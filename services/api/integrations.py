from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Callable, Generic, Mapping, Protocol, TypeVar

T = TypeVar("T")


class DataMode(StrEnum):
    LIVE = "live"
    SAMPLE = "sample"
    UNAVAILABLE = "unavailable"


class IntegrationStatus(StrEnum):
    ACTIVE = "active"
    PENDING_ACCESS = "pending-access"
    BLOCKED = "blocked"
    DEPRECATED = "deprecated"


@dataclass(frozen=True)
class Provenance:
    source: str
    mode: DataMode
    as_of: date | None


@dataclass(frozen=True)
class IntegrationResult(Generic[T]):
    value: T | None
    provenance: Provenance
    status: IntegrationStatus
    detail: str | None = None

    @property
    def available(self) -> bool:
        return self.value is not None


class RateLimitError(Exception):
    def __init__(self, retry_after_seconds: int | None = None):
        self.retry_after_seconds = retry_after_seconds
        super().__init__("Provider rate limit reached.")


class SourcePort(Protocol[T]):
    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[T]: ...


class MarketDataProvider(SourcePort[T], Protocol[T]):
    pass


class EndOfDayDataSource(SourcePort[T], Protocol[T]):
    pass


class MutualFundSource(SourcePort[T], Protocol[T]):
    pass


class RatesSource(SourcePort[T], Protocol[T]):
    pass


class DocumentSource(SourcePort[T], Protocol[T]):
    pass


class TranscriptSource(SourcePort[T], Protocol[T]):
    pass


class NewsSource(SourcePort[T], Protocol[T]):
    pass


class LLMProvider(SourcePort[T], Protocol[T]):
    pass


class EmbeddingProvider(SourcePort[list[float]], Protocol):
    pass


class SpeechProvider(SourcePort[T], Protocol[T]):
    pass


class PushProvider(SourcePort[T], Protocol[T]):
    pass


PORT_FIXTURES: dict[str, object] = {
    "MarketDataProvider": {
        "symbol": "DEMO",
        "price": 100.0,
        "currency": "INR",
        "instrument_type": "synthetic-equity",
    },
    "EndOfDayDataSource": {
        "symbol": "DEMO",
        "date": "2024-12-31",
        "open": 99.0,
        "high": 102.0,
        "low": 98.0,
        "close": 100.0,
        "volume": 1000,
        "currency": "INR",
    },
    "MutualFundSource": {
        "scheme_id": "SAMPLE-INDEX-FUND",
        "nav": 100.0,
        "currency": "INR",
        "valuation_date": "2024-12-31",
    },
    "RatesSource": {
        "instrument": "SAMPLE-91D-TBILL",
        "rate_percent": 6.5,
        "unit": "percent",
        "observation_date": "2024-12-31",
    },
    "DocumentSource": {
        "document_id": "SAMPLE-DOCUMENT",
        "text": "Synthetic document fixture; not a licensed source.",
        "license": "synthetic",
    },
    "TranscriptSource": {
        "media_id": "SAMPLE-TRANSCRIPT",
        "segments": [],
        "license": "synthetic",
    },
    "NewsSource": {
        "article_id": "SAMPLE-NEWS",
        "title": "Synthetic news fixture",
        "published_at": "2024-12-31",
        "url": None,
    },
    "LLMProvider": {"output": "I don't have a reliable source for this.", "citations": []},
    "EmbeddingProvider": [0.0] * 256,
    "SpeechProvider": {"transcript": "", "audio": None, "language": "en"},
    "PushProvider": {"accepted": False, "delivery_id": None},
}


class FixtureAdapter(Generic[T]):
    def __init__(self, source: str, as_of: date, fixture: T):
        self.source = source
        self.as_of = as_of
        self.fixture = fixture

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[T]:
        return IntegrationResult(
            value=self.fixture,
            provenance=Provenance(self.source, DataMode.SAMPLE, self.as_of),
            status=IntegrationStatus.ACTIVE,
        )


class UnavailableAdapter(Generic[T]):
    def __init__(self, source: str, detail: str = "Source access is pending."):
        self.source = source
        self.detail = detail

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[T]:
        return IntegrationResult(
            value=None,
            provenance=Provenance(self.source, DataMode.UNAVAILABLE, None),
            status=IntegrationStatus.PENDING_ACCESS,
            detail=self.detail,
        )


class RealAdapter(Generic[T]):
    def __init__(
        self,
        source: str,
        fetcher: Callable[[Mapping[str, str] | None], tuple[T, date]] | None = None,
        *,
        feature_enabled: bool = False,
        license_confirmed: bool = False,
    ):
        self.source = source
        self.fetcher = fetcher
        self.feature_enabled = feature_enabled
        self.license_confirmed = license_confirmed

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[T]:
        if not self.feature_enabled or not self.license_confirmed or self.fetcher is None:
            return UnavailableAdapter[T](
                self.source,
                "Live access is disabled until a licensed adapter is configured.",
            ).fetch(query)

        try:
            value, as_of = self.fetcher(query)
        except PermissionError:
            return UnavailableAdapter[T](self.source, "Provider access was denied.").fetch(query)
        except RateLimitError as error:
            retry_after = error.retry_after_seconds
            detail = "rate-limited" if retry_after is None else f"rate-limited; retry-after={retry_after}"
            return IntegrationResult(
                value=None,
                provenance=Provenance(self.source, DataMode.UNAVAILABLE, None),
                status=IntegrationStatus.BLOCKED,
                detail=detail,
            )
        except (ConnectionError, TimeoutError) as error:
            return IntegrationResult(
                value=None,
                provenance=Provenance(self.source, DataMode.UNAVAILABLE, None),
                status=IntegrationStatus.BLOCKED,
                detail=type(error).__name__,
            )

        return IntegrationResult(
            value=value,
            provenance=Provenance(self.source, DataMode.LIVE, as_of),
            status=IntegrationStatus.ACTIVE,
        )


class FallbackAdapter(Generic[T]):
    def __init__(self, primary: SourcePort[T], fallback: SourcePort[T]):
        self.primary = primary
        self.fallback = fallback

    def fetch(self, query: Mapping[str, str] | None = None) -> IntegrationResult[T]:
        result = self.primary.fetch(query)
        return result if result.available else self.fallback.fetch(query)


@dataclass(frozen=True)
class AdapterSet(Generic[T]):
    real: RealAdapter[T]
    fixture: FixtureAdapter[T]
    unavailable: UnavailableAdapter[T]


def adapters_for_port(
    port: str,
    *,
    real_source: str,
    fixture: T | None = None,
    fixture_source: str | None = None,
    as_of: date = date(2025, 1, 1),
    fetcher: Callable[[Mapping[str, str] | None], tuple[T, date]] | None = None,
    feature_enabled: bool = False,
    license_confirmed: bool = False,
) -> AdapterSet[T | object]:
    if port not in PORT_FIXTURES:
        raise ValueError(f"No normalized sample fixture is registered for port {port!r}.")
    fixture_value = fixture if fixture is not None else PORT_FIXTURES[port]
    sample_source = fixture_source or f"Rbuta synthetic {port} fixture"
    return AdapterSet(
        real=RealAdapter(
            real_source,
            fetcher,
            feature_enabled=feature_enabled,
            license_confirmed=license_confirmed,
        ),
        fixture=FixtureAdapter(sample_source, as_of, fixture_value),
        unavailable=UnavailableAdapter(real_source),
    )


def select_adapter(
    adapters: AdapterSet[T],
    mode: DataMode | str,
) -> SourcePort[T]:
    try:
        requested_mode = DataMode(mode)
    except ValueError:
        requested_mode = DataMode.UNAVAILABLE

    if requested_mode is DataMode.SAMPLE:
        return adapters.fixture
    if requested_mode is DataMode.UNAVAILABLE:
        return adapters.unavailable
    return FallbackAdapter(adapters.real, adapters.fixture)