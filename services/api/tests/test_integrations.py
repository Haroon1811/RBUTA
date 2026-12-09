from datetime import date
from pathlib import Path

import yaml

from services.api.integrations import (
    DataMode,
    FallbackAdapter,
    FixtureAdapter,
    IntegrationStatus,
    RealAdapter,
    RateLimitError,
    UnavailableAdapter,
    adapters_for_port,
    select_adapter,
)
from services.api.providers import configured_market_data_provider

ROOT = Path(__file__).resolve().parents[3]


def test_fixture_and_unavailable_adapters_follow_shared_contract() -> None:
    fixture = FixtureAdapter("sample", date(2025, 1, 1), {"price": 100}).fetch()
    unavailable = UnavailableAdapter[dict]("licensed-source").fetch()

    assert fixture.available
    assert fixture.provenance.mode is DataMode.SAMPLE
    assert fixture.status is IntegrationStatus.ACTIVE
    assert fixture.provenance.as_of == date(2025, 1, 1)
    assert unavailable.value is None
    assert unavailable.provenance.mode is DataMode.UNAVAILABLE
    assert unavailable.status is IntegrationStatus.PENDING_ACCESS


def test_real_adapter_requires_feature_flag_and_license() -> None:
    adapter = RealAdapter("live", lambda _query: {"price": 123}, feature_enabled=True)
    result = adapter.fetch()

    assert result.value is None
    assert result.status is IntegrationStatus.PENDING_ACCESS
    assert result.provenance.mode is DataMode.UNAVAILABLE


def test_live_adapter_falls_back_to_fixture_when_access_is_pending() -> None:
    live = RealAdapter("live")
    fixture = FixtureAdapter("sample", date(2025, 1, 1), {"price": 100})
    result = FallbackAdapter(live, fixture).fetch()

    assert result.value == {"price": 100}
    assert result.provenance.mode is DataMode.SAMPLE


def test_enabled_licensed_adapter_returns_live_provenance() -> None:
    adapter = RealAdapter(
        "configured-source",
        lambda _query: ({"price": 123}, date(2025, 1, 2)),
        feature_enabled=True,
        license_confirmed=True,
    )
    result = adapter.fetch()

    assert result.value == {"price": 123}
    assert result.provenance.mode is DataMode.LIVE
    assert result.provenance.as_of == date(2025, 1, 2)
    assert result.status is IntegrationStatus.ACTIVE


def test_rate_limited_adapter_returns_typed_block_and_falls_back() -> None:
    def rate_limited(_query):
        raise RateLimitError(30)

    live = RealAdapter(
        "limited-source",
        rate_limited,
        feature_enabled=True,
        license_confirmed=True,
    )
    fixture = FixtureAdapter("synthetic-fallback", date(2025, 1, 1), {"price": 100})

    blocked = live.fetch()
    fallback = FallbackAdapter(live, fixture).fetch()

    assert blocked.status is IntegrationStatus.BLOCKED
    assert blocked.detail == "rate-limited; retry-after=30"
    assert fallback.value == {"price": 100}
    assert fallback.provenance.mode is DataMode.SAMPLE


def test_provider_factory_defaults_to_sample_and_guards_live_mode(monkeypatch) -> None:
    monkeypatch.delenv("RBUTA_MARKET_DATA_MODE", raising=False)
    assert configured_market_data_provider().fetch().provenance.mode is DataMode.SAMPLE

    monkeypatch.setenv("RBUTA_MARKET_DATA_MODE", "live")
    monkeypatch.setenv("RBUTA_LIVE_DATA_ENABLED", "true")
    monkeypatch.setenv("RBUTA_MARKET_DATA_LICENSE_CONFIRMED", "false")
    result = configured_market_data_provider().fetch()
    assert result.provenance.mode is DataMode.SAMPLE
    assert result.provenance.source.startswith("Rbuta synthetic")

    monkeypatch.setenv("RBUTA_MARKET_DATA_MODE", "unavailable")
    assert configured_market_data_provider().fetch().provenance.mode is DataMode.UNAVAILABLE


def test_registry_entries_have_declared_ports_and_source_docs() -> None:
    registry = yaml.safe_load((ROOT / "integrations" / "registry.yaml").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        assert source["mode"] in {mode.value for mode in DataMode}
        assert source["status"] in {status.value for status in IntegrationStatus}
        assert (ROOT / "docs" / "integrations" / f"{source['name']}.md").is_file()

        import services.api.integrations as integration_ports

        assert hasattr(integration_ports, source["port"])


def test_each_registered_port_has_fixture_unavailable_and_fallback_adapters() -> None:
    registry = yaml.safe_load((ROOT / "integrations" / "registry.yaml").read_text(encoding="utf-8"))
    ports = {source["port"] for source in registry["sources"]}

    for port in ports:
        adapters = adapters_for_port(port, real_source=f"live-{port}")
        fixture = adapters.fixture.fetch()
        unavailable = adapters.unavailable.fetch()
        live = adapters.real.fetch()
        fallback = select_adapter(adapters, DataMode.LIVE).fetch()

        assert fixture.available
        assert fixture.provenance.mode is DataMode.SAMPLE
        assert fixture.provenance.source.startswith("Rbuta synthetic")
        assert unavailable.value is None
        assert unavailable.status is IntegrationStatus.PENDING_ACCESS
        assert live.value is None
        assert live.status is IntegrationStatus.PENDING_ACCESS
        assert fallback.available
        assert fallback.provenance.mode is DataMode.SAMPLE