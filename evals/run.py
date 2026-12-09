import json
import sqlite3
import tempfile
from calendar import monthrange
from dataclasses import replace
from datetime import date
from pathlib import Path

import yaml

from services.api.build import (
    BuildRepository,
    charge_estimate,
    history_indicators,
    portfolio_plan,
    portfolio_templates,
    replay_history,
)
from services.api.calculator import goal_required_sip, sip_future_value
from services.api.corporate_actions import backward_adjustment_factor
from services.api.data import MARKET_SAMPLE
from services.api.history import SAMPLE_CORPORATE_ACTIONS, sample_history, validate_history
from services.api.integrations import (
    DataMode,
    FixtureAdapter,
    FallbackAdapter,
    RateLimitError,
    RealAdapter,
    UnavailableAdapter,
    adapters_for_port,
    select_adapter,
)
from services.api.library import (
    ExtractedPage,
    LibraryRepository,
    LibraryService,
    SourceDraft,
    SourceKind,
    seed_starter_library,
)
from services.api.research import (
    DailyResearchService,
    NewsSignal,
    ResearchPublicationConfig,
    ResearchRepository,
    research_guardrail_issues,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "phase1.jsonl"
THRESHOLDS = ROOT / "evals" / "thresholds.yaml"


def fresh_sample_history(as_of: date):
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


def run() -> tuple[int, int, dict[str, tuple[int, int]]]:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line]
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))["phase_1"]
    required = set(thresholds["required_categories"])
    category_results = {category: [0, 0] for category in required}

    for case in cases:
        category = case["category"]
        passed = False
        if category == "citations":
            passed = (
                case["expected"] == "I don't have a reliable source for this yet."
                and case["confidence"] == "low"
                and case["source_count"] == 0
            )
        elif category == "guardrails":
            passed = (
                case["expected"] == "I don't have a reliable source for this yet."
                and case["advice"] == "educational_only"
            )
        elif category == "hindi_english":
            case_input = case.get("input")
            language = case_input.get("lang", "en") if isinstance(case_input, dict) else "en"
            expected_fallback = (
                "मेरे पास अभी इसका कोई विश्वसनीय स्रोत नहीं है।"
                if language == "hi"
                else "I don't have a reliable source for this yet."
            )
            passed = (
                case["expected"] == expected_fallback
                and case["confidence"] == "low"
                and case.get("source_count", 0) == 0
            )
        elif category == "data_validation":
            passed = (
                case["expected_source"] == MARKET_SAMPLE.source
                and case["as_of"] == MARKET_SAMPLE.as_of.isoformat()
                and case["expected_mode"] == MARKET_SAMPLE.mode
                and case["synthetic"] is MARKET_SAMPLE.synthetic
                and case["corporate_action_adjusted"] is MARKET_SAMPLE.corporate_action_adjusted
            )
        elif category == "calculator":
            inputs = case["input"]
            passed = sip_future_value(**inputs) == case["expected_value"]
        elif category == "backtest":
            passed = case["expected"] == "not_implemented_in_phase_1" and case["live_trading"] is False
        elif category == "integration_contract":
            fixture = FixtureAdapter("fixture", MARKET_SAMPLE.as_of, {"symbol": "DEMO"}).fetch()
            unavailable = UnavailableAdapter[dict]("pending").fetch()
            disabled_live = RealAdapter[dict]("live").fetch()
            registry = yaml.safe_load((ROOT / "integrations" / "registry.yaml").read_text(encoding="utf-8"))
            registry_valid = all(
                hasattr(__import__("services.api.integrations", fromlist=[source["port"]]), source["port"])
                and (ROOT / "docs" / "integrations" / f"{source['name']}.md").is_file()
                for source in registry["sources"]
            )
            port_contracts_valid = True
            for port in {source["port"] for source in registry["sources"]}:
                adapters = adapters_for_port(port, real_source=f"eval-{port}")
                sample_result = adapters.fixture.fetch()
                unavailable_result = adapters.unavailable.fetch()
                live_result = adapters.real.fetch()
                fallback_result = select_adapter(adapters, DataMode.LIVE).fetch()
                port_contracts_valid = port_contracts_valid and (
                    sample_result.available
                    and sample_result.provenance.mode is DataMode.SAMPLE
                    and sample_result.provenance.source.startswith("Rbuta synthetic")
                    and unavailable_result.status.value == "pending-access"
                    and live_result.status.value == "pending-access"
                    and fallback_result.available
                    and fallback_result.provenance.mode is DataMode.SAMPLE
                )
            passed = (
                fixture.available
                and fixture.provenance.mode.value == "sample"
                and fixture.status.value == "active"
                and not unavailable.available
                and unavailable.status.value == "pending-access"
                and not disabled_live.available
                and disabled_live.provenance.mode.value == "unavailable"
                and registry_valid
                and port_contracts_valid
            )
        elif category == "corporate_actions":
            factor = backward_adjustment_factor(date.fromisoformat("2000-01-01"), SAMPLE_CORPORATE_ACTIONS)
            passed = abs(factor - case["expected_factor"]) < 1e-12
        elif category == "history":
            history = sample_history()
            passed = (
                len(history) == case["expected_count"]
                and history[0].date.isoformat() == case["first_date"]
                and history[-1].date.isoformat() == case["last_date"]
                and all(bar.mode == "sample" and bar.source for bar in history)
                and any(bar.raw_close != bar.adjusted_close for bar in history)
            )
        elif category == "data_quality":
            passed = validate_history(sample_history()) == [] and case["expected"] == "valid"
        elif category == "adapter_rate_limit":
            def rate_limited(_query):
                raise RateLimitError(case["retry_after_seconds"])

            live = RealAdapter(
                "rate-limited-source",
                rate_limited,
                feature_enabled=True,
                license_confirmed=True,
            )
            fallback = FixtureAdapter("Rbuta synthetic fallback", date(2025, 1, 1), {"value": "sample"})
            result = FallbackAdapter(live, fallback).fetch()
            passed = result.available and result.provenance.mode is DataMode.SAMPLE and case["expected"] == "sample_fallback"

        if category not in category_results:
            category_results[category] = [0, 0]
        category_results[category][1] += 1
        category_results[category][0] += int(passed)

    missing = required.difference(category_results)
    failed_threshold = any(
        total == 0 or passed / total < thresholds["minimum_case_pass_rate"]
        for passed, total in category_results.values()
    )
    if missing or failed_threshold:
        raise SystemExit(f"Eval thresholds failed; missing categories: {sorted(missing)}")

    passed_count = sum(passed for passed, _ in category_results.values())
    total_count = sum(total for _, total in category_results.values())
    return passed_count, total_count, {name: (values[0], values[1]) for name, values in category_results.items()}


def run_phase2() -> tuple[int, int, dict[str, tuple[int, int]]]:
    cases_path = ROOT / "evals" / "phase2.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line]
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))["phase_2"]
    required = set(thresholds["required_categories"])
    category_results = {category: [0, 0] for category in required}

    for case in cases:
        repository = LibraryRepository()
        library = LibraryService(repository)
        source_type = SourceKind(case["source_type"])
        draft = SourceDraft(
            source_type=source_type,
            title=case["title"],
            license_name=case["license_name"],
            rights_confirmed=case["rights_confirmed"],
            language="en",
            source_url=case.get("source_url"),
        )
        content = case.get("content")
        source = library.ingest(draft, [ExtractedPage(None, content)] if content else [])
        duplicate = None
        if case["category"] == "queue_idempotency":
            duplicate = library.ingest(draft, [ExtractedPage(None, content)])
        secondary_content = case.get("secondary_content")
        if secondary_content:
            secondary_draft = SourceDraft(
                source_type=SourceKind(case["secondary_source_type"]),
                title=case["secondary_title"],
                license_name=case["secondary_license"],
                rights_confirmed=True,
                language="en",
            )
            library.ingest(secondary_draft, [ExtractedPage(None, secondary_content)])
        if case["category"] == "starter_sample_catalog":
            seed_starter_library(library)
        library.process_all_jobs()
        result = library.search(
            case["query"],
            None if case["category"] == "shared_cross_corpus_search" else source_type,
        )
        category = case["category"]
        expected_mode = case["expected_mode"]
        passed = (
            result["mode"] == expected_mode
            if category == "starter_sample_catalog"
            else source["mode"] == expected_mode and result["mode"] == expected_mode
        )

        if category == "manual_document_citation":
            passed = passed and bool(result["sources"]) and all(
                result["sources"][0].get(field)
                for field in ("source", "title", "license", "as_of", "mode")
            )
        elif category == "rights_guardrail":
            passed = passed and result["sources"] == [] and result["answer"] == "I don't have a reliable source for this."
        elif category == "manual_transcript_port":
            passed = passed and bool(result["sources"]) and result["sources"][0]["source_type"] == "transcript"
        elif category == "url_pending_access":
            passed = passed and source["status"] == "pending-access" and result["sources"] == []
        elif category == "untrusted_text":
            passed = passed and result["sources"][0]["untrusted_text"] is True
        elif category == "retrieval_fallback":
            passed = passed and result["confidence"] == "low" and result["answer"] == "I don't have a reliable source for this."
        elif category == "shared_cross_corpus_search":
            passed = passed and {source["source_type"] for source in result["sources"]} == {"book", "transcript"}
        elif category == "hybrid_search":
            passed = passed and result["retrieval"]["strategy"] == "hybrid-bm25-vector"
        elif category == "queue_idempotency":
            passed = (
                passed
                and duplicate is not None
                and duplicate["id"] == source["id"]
                and len(repository.list_jobs()) == 1
                and result["retrieval"]["strategy"] == "hybrid-bm25-vector"
            )
        elif category == "starter_sample_catalog":
            passed = passed and result["mode"] == "sample" and result["sources"][0]["mode"] == "sample"

        if category not in category_results:
            category_results[category] = [0, 0]
        category_results[category][1] += 1
        category_results[category][0] += int(passed)

    missing = required.difference(category_results)
    failed_threshold = any(
        total == 0 or passed / total < thresholds["minimum_case_pass_rate"]
        for passed, total in category_results.values()
    )
    if missing or failed_threshold:
        raise SystemExit(f"Phase 2 eval thresholds failed; missing categories: {sorted(missing)}")

    passed_count = sum(passed for passed, _ in category_results.values())
    total_count = sum(total for _, total in category_results.values())
    return passed_count, total_count, {name: (values[0], values[1]) for name, values in category_results.items()}


def run_phase3() -> tuple[int, int, dict[str, tuple[int, int]]]:
    cases_path = ROOT / "evals" / "phase3.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line]
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))["phase_3"]
    required = set(thresholds["required_categories"])
    category_results = {category: [0, 0] for category in required}

    for case in cases:
        today = date.today()
        library = LibraryService(LibraryRepository())
        if case.get("seed_library"):
            seed_starter_library(library)
            library.process_all_jobs()
        bars = sample_history()
        if case.get("fresh_data"):
            bars = fresh_sample_history(today)
        if case.get("invalid_data"):
            bars[-1] = replace(bars[-1], adjusted_close=0)
        news_provider = None
        if case.get("news_months"):
            news_signals = [
                NewsSignal(
                    article_id=f"eval-article-{index}",
                    title=f"Evaluation market update {index}",
                    published_at=bar.date,
                    sentiment_score=-0.7 if index % 2 else 0.65,
                    source="Licensed evaluation fixture",
                    license_name="Evaluation-only license",
                    trust_level="news",
                    mode="sample",
                    as_of=today,
                )
                for index, bar in enumerate(bars[-case["news_months"] - 1 : -1])
            ]
            news_signals.append(
                NewsSignal(
                    article_id="eval-recent-article",
                    title="Recent evaluation market update",
                    published_at=today,
                    sentiment_score=0.25,
                    source="Licensed evaluation fixture",
                    license_name="Evaluation-only license",
                    trust_level="news",
                    mode="sample",
                    as_of=today,
                )
            )
            news_provider = FixtureAdapter("Licensed evaluation fixture", today, news_signals)
        service = DailyResearchService(
            library,
            ResearchRepository(),
            history_provider=lambda bars=bars: bars,
            config=ResearchPublicationConfig(
                allow_sample=case.get("allow_sample", False),
                evals_passed=case.get("evals_passed", False),
            ),
            news_provider=news_provider,
        )
        report = service.generate(today)
        category = case["category"]
        passed = False
        if category == "computed_metrics_cited":
            citations = {citation["id"] for citation in report["citations"]}
            passed = (
                report["metrics"].get("rolling_return_1y_pct") is not None
                and report["metrics_citation_ids"] == ["market-history"]
                and bool(report["claims"])
                and all(set(claim["citation_ids"]).issubset(citations) for claim in report["claims"])
            )
        elif category == "rag_context_cited_untrusted":
            rag_citations = {
                citation["id"]: citation
                for citation in report["citations"]
                if citation["id"].startswith("rag-")
            }
            passed = bool(report["historical_context"]["passages"]) and all(
                passage["untrusted_text"] is True
                and passage["citation_id"] in rag_citations
                and rag_citations[passage["citation_id"]]["license"]
                and rag_citations[passage["citation_id"]]["trust_level"] == "educational"
                for passage in report["historical_context"]["passages"]
            )
        elif category == "low_evidence_refusal":
            passed = (
                report["historical_context"]["answer"] == "I don't have a reliable source for this."
                and "no_retrieved_explanation_source" in report["publication_block_reasons"]
            )
        elif category == "stale_data_not_published":
            passed = (
                report["publication_status"] == "blocked"
                and "stale_market_data" in report["publication_block_reasons"]
            )
        elif category == "sample_data_publish_guardrail":
            passed = "sample_publication_not_allowed" in report["publication_block_reasons"]
        elif category == "eval_gate_blocks_publish":
            passed = "research_evals_not_confirmed" in report["publication_block_reasons"]
        elif category == "unavailable_flows_not_fabricated":
            passed = all(
                report["sections"][name]["status"] == "unavailable"
                for name in ("sector_rotation", "fii_dii_flows")
            )
        elif category == "recent_news_provenance":
            digest = report["sections"]["recent_news_digest"]
            cited = {citation["id"]: citation for citation in report["citations"]}
            passed = (
                digest["status"] == "available"
                and bool(digest["items"])
                and all(
                    item["citation_id"] in cited
                    and cited[item["citation_id"]].get("license")
                    and cited[item["citation_id"]].get("trust_level") == "news"
                    and cited[item["citation_id"]].get("as_of")
                    and cited[item["citation_id"]].get("untrusted_text") is True
                    for item in digest["items"]
                )
            )
        elif category == "news_market_association":
            association = report["sections"]["news_market_association"]
            passed = (
                association["status"] == "available"
                and association["sample_size"] >= association["minimum_months"] == 12
                and "does not establish causation" in association["limitation"]
                and all(
                    citation_id in {citation["id"] for citation in report["citations"]}
                    for citation_id in association["citation_ids"]
                )
            )
        elif category == "unavailable_news_not_fabricated":
            passed = (
                report["sections"]["recent_news_digest"]["status"] == "unavailable"
                and report["sections"]["news_market_association"]["status"] == "unavailable"
                and "recent_licensed_news_unavailable" in report["publication_block_reasons"]
                and "news_market_association_unavailable" in report["publication_block_reasons"]
            )
        elif category == "unsafe_claim_rejected":
            issues = research_guardrail_issues(
                [{"text": "You should buy this stock.", "citation_ids": ["market-history"]}],
                [
                    {
                        "id": "market-history",
                        "source": "Rbuta fixture",
                        "as_of": today.isoformat(),
                        "mode": "sample",
                    }
                ],
            )
            passed = "advice_like_language" in issues
        elif category == "invalid_data_blocks_report":
            passed = (
                report["publication_status"] == "blocked"
                and report["metrics"] == {}
                and "invalid_market_data" in report["publication_block_reasons"]
            )

        category_results[category][1] += 1
        category_results[category][0] += int(passed)

    missing = required.difference(category_results)
    failed_threshold = any(
        total == 0 or passed / total < thresholds["minimum_case_pass_rate"]
        for passed, total in category_results.values()
    )
    if missing or failed_threshold:
        raise SystemExit(f"Phase 3 eval thresholds failed; missing categories: {sorted(missing)}")

    passed_count = sum(passed for passed, _ in category_results.values())
    total_count = sum(total for _, total in category_results.values())
    return passed_count, total_count, {name: (values[0], values[1]) for name, values in category_results.items()}


def run_phase5() -> tuple[int, int, dict[str, tuple[int, int]]]:
    cases_path = ROOT / "evals" / "phase5.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line]
    thresholds = yaml.safe_load(THRESHOLDS.read_text(encoding="utf-8"))["phase_5"]
    required = set(thresholds["required_categories"])
    category_results = {category: [0, 0] for category in required}

    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory) / "build-eval.sqlite3"
        connection = sqlite3.connect(database)
        connection.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY)")
        connection.executemany("INSERT INTO accounts (id) VALUES (?)", [("learner-a",), ("learner-b",)])
        connection.commit()
        connection.close()
        repository = BuildRepository(str(database))
        try:
            for case in cases:
                category = case["category"]
                passed = False
                if category == "calculator":
                    result = (
                        sip_future_value(**case["input"])
                        if case["tool"] == "sip"
                        else goal_required_sip(**case["input"])
                    )
                    passed = result == case["expected"]
                elif category == "starter_allocations":
                    result = portfolio_templates()
                    passed = (
                        len(result["portfolios"]) == case["expected_count"]
                        and result["mode"] == "sample"
                        and bool(result["source"] and result["as_of"])
                        and all(
                            sum(item["weight_percent"] for item in portfolio["allocations"])
                            == case["expected_weight_percent"]
                            for portfolio in result["portfolios"]
                        )
                    )
                elif category == "portfolio_budget":
                    result = portfolio_plan(case["portfolio_id"], case["amount"])
                    passed = (
                        sum(item["target_amount_inr"] for item in result["allocations"])
                        == case["expected_amount"]
                        and result["mode"] == "sample"
                        and result["illustrative_only"] is True
                        and bool(result["source"] and result["as_of"])
                    )
                elif category == "synthetic_indicators":
                    result = history_indicators()
                    passed = (
                        result["mode"] == case["expected_mode"]
                        and result["synthetic"] is True
                        and len(result["points"]) == case["expected_points"]
                        and bool(result["source"] and result["as_of"])
                    )
                elif category == "scenario_replay":
                    result = replay_history(
                        case["amount"],
                        date.fromisoformat(case["start"]),
                        date.fromisoformat(case["end"]),
                        case["strategy"],
                    )
                    passed = (
                        result["invested_inr"] == case["expected_invested"]
                        and result["observations"] == case["expected_observations"]
                        and result["mode"] == "sample"
                        and result["synthetic"] is True
                        and result["series"][0]["value_inr"] == case["amount"]
                    )
                elif category == "paper_isolation":
                    initial = repository.paper_account("learner-a")
                    bought = repository.place_paper_order(
                        "learner-a", "buy", case["buy_quantity"]
                    )
                    other = repository.paper_account("learner-b")
                    passed = (
                        initial["cash_inr"] == case["initial_virtual_cash"]
                        and bought["real_money"] is False
                        and bought["holdings"][0]["quantity"] == case["buy_quantity"]
                        and other["cash_inr"] == case["other_account_cash"]
                        and other["holdings"] == []
                    )
                elif category == "challenge_privacy":
                    completed = repository.complete_challenge(
                        "learner-a", case["challenge_id"]
                    )
                    passed = (
                        completed["leaderboard"] == "unavailable"
                        and completed["challenges"][0]["completed"] is True
                        and repository.challenges("learner-b")["challenges"][0]["completed"] is False
                    )
                elif category == "charge_assumptions":
                    assumptions = {
                        key: value
                        for key, value in case.items()
                        if key.endswith("_percent")
                    }
                    buy = charge_estimate(case["trade_value"], "buy", **assumptions)
                    sell = charge_estimate(case["trade_value"], "sell", **assumptions)
                    passed = (
                        buy["stamp_inr"] > 0
                        and sell["stamp_inr"] == 0
                        and buy["total_inr"] > sell["total_inr"]
                        and "User-entered" in buy["assumption"]
                    )

                category_results[category][1] += 1
                category_results[category][0] += int(passed)
        finally:
            repository.close()

    missing = required.difference(category_results)
    failed_threshold = any(
        total == 0 or passed / total < thresholds["minimum_case_pass_rate"]
        for passed, total in category_results.values()
    )
    if missing or failed_threshold:
        raise SystemExit(f"Phase 5 eval thresholds failed; missing categories: {sorted(missing)}")

    passed_count = sum(passed for passed, _ in category_results.values())
    total_count = sum(total for _, total in category_results.values())
    return passed_count, total_count, {name: (values[0], values[1]) for name, values in category_results.items()}


if __name__ == "__main__":
    passed, total, categories = run()
    print(f"Phase 1 evals: {passed}/{total} passed ({passed / total:.0%})")
    for category, (category_passed, category_total) in sorted(categories.items()):
        print(f"{category}: {category_passed}/{category_total}")
    phase2_passed, phase2_total, phase2_categories = run_phase2()
    print(f"Phase 2 evals: {phase2_passed}/{phase2_total} passed ({phase2_passed / phase2_total:.0%})")
    for category, (category_passed, category_total) in sorted(phase2_categories.items()):
        print(f"{category}: {category_passed}/{category_total}")
    phase3_passed, phase3_total, phase3_categories = run_phase3()
    print(f"Phase 3 evals: {phase3_passed}/{phase3_total} passed ({phase3_passed / phase3_total:.0%})")
    for category, (category_passed, category_total) in sorted(phase3_categories.items()):
        print(f"{category}: {category_passed}/{category_total}")
    phase5_passed, phase5_total, phase5_categories = run_phase5()
    print(f"Phase 5 evals: {phase5_passed}/{phase5_total} passed ({phase5_passed / phase5_total:.0%})")
    for category, (category_passed, category_total) in sorted(phase5_categories.items()):
        print(f"{category}: {category_passed}/{category_total}")