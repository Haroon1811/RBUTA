from calendar import monthrange
from dataclasses import replace
from datetime import date, timedelta

from fastapi.testclient import TestClient

from services.api.history import sample_history
from services.api.integrations import FixtureAdapter
from services.api.library import LibraryRepository, LibraryService, seed_starter_library
from services.api.research import (
    DailyResearchService,
    NewsSignal,
    ResearchPublicationConfig,
    ResearchRepository,
    calculate_news_market_association,
    calculate_research_metrics,
    research_guardrail_issues,
    validate_news_signals,
)
from services.api.main import app


def build_library(with_starter: bool = True) -> LibraryService:
    library = LibraryService(LibraryRepository())
    if with_starter:
        seed_starter_library(library)
        library.process_all_jobs()
    return library


def fresh_sample_history(as_of: date) -> list:
    bars = sample_history()
    final_month = as_of.year * 12 + as_of.month - 1
    fresh_bars = []
    for index, bar in enumerate(bars):
        month_index = final_month - (len(bars) - index - 1)
        year, month_offset = divmod(month_index, 12)
        month = month_offset + 1
        observation_date = date(year, month, min(as_of.day, monthrange(year, month)[1]))
        fresh_bars.append(replace(bar, date=observation_date, as_of=as_of))
    return fresh_bars


def licensed_news_fixture(today: date, bars: list, history_months: int = 12) -> FixtureAdapter:
    signals = [
        NewsSignal(
            article_id=f"historical-{index}",
            title=f"Historical market update {index}",
            published_at=bar.date,
            sentiment_score=(-0.7 if index % 2 else 0.65),
            source="Licensed evaluation fixture",
            license_name="Evaluation-only license",
            trust_level="news",
            mode="sample",
            as_of=today,
        )
        for index, bar in enumerate(bars[-history_months - 1 : -1])
    ]
    signals.append(
        NewsSignal(
            article_id="recent-headline",
            title="Recent market context",
            published_at=today,
            sentiment_score=0.25,
            source="Licensed evaluation fixture",
            license_name="Evaluation-only license",
            trust_level="news",
            mode="sample",
            as_of=today,
            short_excerpt="Excerpt is not licensed for display.",
            excerpt_allowed=False,
        )
    )
    return FixtureAdapter("Licensed evaluation fixture", today, signals)


def test_metrics_are_computed_from_adjusted_history() -> None:
    bars = sample_history()
    metrics = calculate_research_metrics(bars)
    expected_return = (bars[-1].adjusted_close / bars[-13].adjusted_close - 1) * 100

    assert metrics["rolling_return_1y_pct"] == round(expected_return, 2)
    assert metrics["maximum_drawdown_pct"] <= 0
    assert metrics["annualized_volatility_pct"] >= 0
    assert metrics["five_year_sip_vs_lumpsum"]["months"] == 60


def test_stale_sample_report_is_cited_and_blocked_from_publication() -> None:
    service = DailyResearchService(build_library())

    report = service.generate(date.today())

    assert report["publication_status"] == "blocked"
    assert "stale_market_data" in report["publication_block_reasons"]
    assert report["mode"] == "sample"
    assert report["claims"]
    assert all(claim["citation_ids"] == ["market-history"] for claim in report["claims"])
    assert report["metrics_citation_ids"] == ["market-history"]
    assert report["historical_context"]["source_count"] > 0
    assert all(passage["untrusted_text"] is True for passage in report["historical_context"]["passages"])
    assert report["sections"]["today_lesson"]["quiz"]["citation_id"] in {
        citation["id"] for citation in report["citations"]
    }
    assert report["sections"]["sector_rotation"]["status"] == "unavailable"
    assert report["sections"]["fii_dii_flows"]["status"] == "unavailable"


def test_publication_requires_fresh_data_sample_permission_and_passed_evals() -> None:
    today = date.today()
    repository = ResearchRepository()
    service = DailyResearchService(
        build_library(),
        repository,
        history_provider=lambda: fresh_sample_history(today),
        config=ResearchPublicationConfig(
            allow_sample=True, evals_passed=True, require_recent_news=False
        ),
    )

    report = service.generate(today)

    assert report["publication_status"] == "published"
    assert report["publication_block_reasons"] == []
    assert repository.latest_published()["report_date"] == report["report_date"]
    assert service.latest_published(today)["report_date"] == report["report_date"]


def test_sample_and_evaluation_gates_block_independently() -> None:
    today = date.today()
    bars = lambda: fresh_sample_history(today)
    sample_blocked = DailyResearchService(
        build_library(),
        history_provider=bars,
        config=ResearchPublicationConfig(
            allow_sample=False, evals_passed=True, require_recent_news=False
        ),
    ).generate(today)
    evals_blocked = DailyResearchService(
        build_library(),
        history_provider=bars,
        config=ResearchPublicationConfig(
            allow_sample=True, evals_passed=False, require_recent_news=False
        ),
    ).generate(today)

    assert "sample_publication_not_allowed" in sample_blocked["publication_block_reasons"]
    assert "research_evals_not_confirmed" in evals_blocked["publication_block_reasons"]


def test_missing_rag_evidence_fails_closed() -> None:
    report = DailyResearchService(
        build_library(with_starter=False),
        history_provider=lambda: fresh_sample_history(date.today()),
        config=ResearchPublicationConfig(allow_sample=True, evals_passed=True),
    ).generate(date.today())

    assert report["historical_context"]["answer"] == "I don't have a reliable source for this."
    assert report["historical_context"]["passages"] == []
    assert "no_retrieved_explanation_source" in report["publication_block_reasons"]


def test_invalid_history_blocks_metrics_instead_of_calculating_them() -> None:
    bars = sample_history()
    bars[-1] = replace(bars[-1], adjusted_close=0)
    report = DailyResearchService(
        build_library(), history_provider=lambda: bars
    ).generate(date.today())

    assert report["data_quality"]["valid"] is False
    assert report["metrics"] == {}
    assert "invalid_market_data" in report["publication_block_reasons"]


def test_history_provider_failure_blocks_without_raising() -> None:
    def broken_history():
        raise RuntimeError("sample provider unavailable")

    report = DailyResearchService(
        build_library(), history_provider=broken_history
    ).generate(date.today())

    assert report["mode"] == "unavailable"
    assert report["metrics"] == {}
    assert "history_provider_failed" in report["data_quality"]["issues"]
    assert report["publication_status"] == "blocked"


def test_news_digest_and_correlation_are_cited_and_non_causal() -> None:
    today = date.today()
    bars = fresh_sample_history(today)
    report = DailyResearchService(
        build_library(),
        history_provider=lambda: bars,
        config=ResearchPublicationConfig(allow_sample=True, evals_passed=True),
        news_provider=licensed_news_fixture(today, bars, history_months=11),
    ).generate(today)

    digest = report["sections"]["recent_news_digest"]
    association = report["sections"]["news_market_association"]
    news_citations = [citation for citation in report["citations"] if citation["id"].startswith("news-")]

    assert digest["status"] == "available"
    assert digest["items"][0]["title"] == "Recent market context"
    assert digest["items"][0]["excerpt"] is None
    assert association["status"] == "available"
    assert association["sample_size"] == 12
    assert "does not establish causation" in association["limitation"]
    assert all(citation["license"] and citation["trust_level"] == "news" for citation in news_citations)
    assert any(claim["id"] == "news-market-association" for claim in report["claims"])


def test_recent_news_is_required_and_no_provider_is_not_fabricated() -> None:
    today = date.today()
    bars = fresh_sample_history(today)
    report = DailyResearchService(
        build_library(),
        history_provider=lambda: bars,
        config=ResearchPublicationConfig(allow_sample=True, evals_passed=True),
    ).generate(today)

    assert report["sections"]["recent_news_digest"]["status"] == "unavailable"
    assert report["sections"]["news_market_association"]["status"] == "unavailable"
    assert report["publication_status"] == "blocked"
    assert "recent_licensed_news_unavailable" in report["publication_block_reasons"]
    assert "news_market_association_unavailable" in report["publication_block_reasons"]


def test_news_correlation_requires_twelve_overlapping_months() -> None:
    today = date.today()
    bars = sample_history()
    provider = licensed_news_fixture(today, bars, history_months=11)
    signals = provider.fetch().value

    association = calculate_news_market_association(bars, signals)

    assert association["status"] == "unavailable"
    assert association["matched_months"] == 11
    assert association["reason"] == "insufficient_overlapping_months"


def test_insufficient_news_history_blocks_publication() -> None:
    today = date.today()
    bars = fresh_sample_history(today)
    report = DailyResearchService(
        build_library(),
        history_provider=lambda: bars,
        config=ResearchPublicationConfig(allow_sample=True, evals_passed=True),
        news_provider=licensed_news_fixture(today, bars, history_months=10),
    ).generate(today)

    assert report["sections"]["recent_news_digest"]["status"] == "available"
    assert report["sections"]["news_market_association"]["status"] == "unavailable"
    assert "news_market_association_unavailable" in report["publication_block_reasons"]


def test_expired_and_unlicensed_news_signals_are_rejected() -> None:
    today = date.today()
    expired = NewsSignal(
        "expired",
        "Expired market update",
        today,
        0.4,
        "Licensed evaluation fixture",
        "Evaluation-only license",
        "news",
        "sample",
        today,
        expires_at=today - timedelta(days=1),
    )
    unlicensed = replace(expired, article_id="unlicensed", expires_at=None, license_name="")

    accepted, issues = validate_news_signals([expired, unlicensed], today)

    assert accepted == []
    assert "expired_news_signal" in issues
    assert "invalid_news_signal" in issues


def test_guardrails_reject_advice_like_or_uncited_claims() -> None:
    citations = [
        {
            "id": "market-history",
            "source": "Rbuta sample history",
            "as_of": "2025-01-01",
            "mode": "sample",
        },
        {
            "id": "rag-untrusted",
            "source": "manual-source:unreviewed",
            "as_of": "2025-01-01",
            "mode": "sample",
            "license": None,
            "trust_level": "unreviewed",
        },
    ]
    issues = research_guardrail_issues(
        [
            {"text": "You should buy this stock.", "citation_ids": ["market-history"]},
            {"text": "An uncited claim.", "citation_ids": []},
        ],
        citations,
    )

    assert "advice_like_language" in issues
    assert "claim_missing_citation" in issues
    assert "rag_citation_not_licensed_or_trusted" in issues


def test_daily_report_repository_persists_latest_report(tmp_path) -> None:
    path = tmp_path / "research.sqlite"
    repository = ResearchRepository(str(path))
    report = DailyResearchService(build_library(), repository).generate(date.today())
    repository.close()

    reopened = ResearchRepository(str(path))
    assert reopened.latest()["report_date"] == report["report_date"]
    assert reopened.latest_published() is None
    reopened.close()


def test_research_api_requires_admin_for_drafts_and_hides_blocked_reports(monkeypatch) -> None:
    token = "research-test-admin"
    monkeypatch.setenv("RBUTA_LIBRARY_ADMIN_TOKEN", token)
    library = build_library()
    research_repository = ResearchRepository()
    research = DailyResearchService(library, research_repository)
    monkeypatch.setattr(app.state, "library_service", library)
    monkeypatch.setattr(app.state, "research_service", research)
    client = TestClient(app)

    assert client.post("/v1/research/daily/generate").status_code == 401
    generated = client.post(
        "/v1/research/daily/generate",
        headers={"X-Library-Admin-Token": token},
    )
    assert generated.status_code == 200
    assert generated.json()["publication_status"] == "blocked"
    assert client.get(
        "/v1/research/daily/preview",
        headers={"X-Library-Admin-Token": token},
    ).status_code == 200
    assert client.get("/v1/research/daily").status_code == 404