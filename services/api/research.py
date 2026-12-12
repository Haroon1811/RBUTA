from __future__ import annotations

import json
import hashlib
import math
import re
import sqlite3
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import stdev
from threading import RLock
from typing import Callable, Sequence
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from services.api.history import HistoryBar, sample_history, validate_history
from services.api.integrations import NewsSource
from services.api.library import LibraryService

ADVICE_PATTERN = re.compile(
    r"\b(?:buy|sell|recommend|should invest|guaranteed|sure[- ]?fire)\b",
    re.IGNORECASE,
)
NO_RELIABLE_SOURCE = "I don't have a reliable source for this."


@dataclass(frozen=True)
class NewsSignal:
    article_id: str
    title: str
    published_at: date
    sentiment_score: float
    source: str
    license_name: str
    trust_level: str
    mode: str
    as_of: date
    source_url: str | None = None
    short_excerpt: str | None = None
    excerpt_allowed: bool = False
    expires_at: date | None = None


def _news_source_citation_id(signal: NewsSignal) -> str:
    identity = f"{signal.source}|{signal.license_name}|{signal.mode}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"news-source-{digest}"


def _news_article_citation_id(signal: NewsSignal) -> str:
    digest = hashlib.sha256(signal.article_id.encode("utf-8")).hexdigest()[:12]
    return f"news-article-{digest}"


def _is_https_url(value: str) -> bool:
    try:
        return urlparse(value).scheme == "https"
    except ValueError:
        return False


def validate_news_signals(signals: Sequence[NewsSignal], today: date) -> tuple[list[NewsSignal], list[str]]:
    valid: list[NewsSignal] = []
    issues: list[str] = []
    seen_articles: set[str] = set()
    for signal in signals:
        if not isinstance(signal, NewsSignal):
            issues.append("invalid_news_signal")
            continue
        invalid = (
            not isinstance(signal.article_id, str)
            or not signal.article_id
            or not isinstance(signal.title, str)
            or not signal.title
            or not isinstance(signal.source, str)
            or not signal.source
            or not isinstance(signal.license_name, str)
            or not signal.license_name
            or type(signal.published_at) is not date
            or type(signal.as_of) is not date
            or (signal.expires_at is not None and type(signal.expires_at) is not date)
            or not isinstance(signal.sentiment_score, (int, float))
            or not math.isfinite(float(signal.sentiment_score))
            or not isinstance(signal.trust_level, str)
            or signal.trust_level not in {"news", "curated", "educational"}
            or not isinstance(signal.mode, str)
            or signal.mode not in {"live", "sample"}
            or not -1 <= signal.sentiment_score <= 1
            or signal.published_at > signal.as_of
            or signal.as_of > today
            or signal.published_at > today
            or (signal.source_url is not None and not isinstance(signal.source_url, str))
            or (
                signal.source_url is not None
                and not _is_https_url(signal.source_url)
            )
            or (signal.short_excerpt is not None and not isinstance(signal.short_excerpt, str))
        )
        if invalid:
            issues.append("invalid_news_signal")
            continue
        if signal.expires_at and signal.expires_at < today:
            issues.append("expired_news_signal")
            continue
        if signal.article_id in seen_articles:
            continue
        seen_articles.add(signal.article_id)
        valid.append(signal)
    return valid, sorted(set(issues))


def calculate_news_market_association(
    bars: Sequence[HistoryBar],
    signals: Sequence[NewsSignal],
    minimum_months: int = 12,
) -> dict[str, object]:
    monthly_returns = {
        (current.date.year, current.date.month): current.adjusted_close / previous.adjusted_close - 1
        for previous, current in zip(bars, bars[1:])
        if previous.adjusted_close > 0
    }
    sentiment_by_month: dict[tuple[int, int], list[float]] = {}
    source_ids_by_month: dict[tuple[int, int], set[str]] = {}
    for signal in signals:
        key = (signal.published_at.year, signal.published_at.month)
        if key not in monthly_returns:
            continue
        sentiment_by_month.setdefault(key, []).append(signal.sentiment_score)
        source_ids_by_month.setdefault(key, set()).add(_news_source_citation_id(signal))

    matched_months = sorted(set(monthly_returns).intersection(sentiment_by_month))
    source_citation_ids = sorted(
        {
            citation_id
            for month in matched_months
            for citation_id in source_ids_by_month[month]
        }
    )
    base: dict[str, object] = {
        "status": "unavailable",
        "method": "Pearson correlation of monthly mean licensed-news sentiment and adjusted monthly returns.",
        "matched_months": len(matched_months),
        "minimum_months": minimum_months,
        "citation_ids": ["market-history", *source_citation_ids] if matched_months else [],
        "limitation": "Observational association only; it does not establish causation or predict future returns.",
    }
    if not signals:
        base["reason"] = "no_licensed_news_signals"
        return base
    if not bars:
        base["reason"] = "no_valid_market_history"
        return base
    if len(matched_months) < minimum_months:
        base["reason"] = "insufficient_overlapping_months"
        return base

    sentiment_values = [
        sum(sentiment_by_month[month]) / len(sentiment_by_month[month])
        for month in matched_months
    ]
    return_values = [monthly_returns[month] for month in matched_months]
    sentiment_mean = sum(sentiment_values) / len(sentiment_values)
    return_mean = sum(return_values) / len(return_values)
    covariance = sum(
        (sentiment - sentiment_mean) * (market_return - return_mean)
        for sentiment, market_return in zip(sentiment_values, return_values)
    )
    sentiment_variance = sum((value - sentiment_mean) ** 2 for value in sentiment_values)
    return_variance = sum((value - return_mean) ** 2 for value in return_values)
    denominator = math.sqrt(sentiment_variance * return_variance)
    if denominator == 0:
        base["reason"] = "zero_variance_series"
        return base

    coefficient = covariance / denominator
    return {
        **base,
        "status": "available",
        "coefficient": round(coefficient, 4),
        "association": "positive" if coefficient > 0.15 else "negative" if coefficient < -0.15 else "near-zero",
        "sample_size": len(matched_months),
        "window_start": date(matched_months[0][0], matched_months[0][1], 1).isoformat(),
        "window_end": date(matched_months[-1][0], matched_months[-1][1], 1).isoformat(),
    }


def calculate_research_metrics(bars: Sequence[HistoryBar]) -> dict[str, object]:
    if not bars:
        return {}

    closes = [bar.adjusted_close for bar in bars]
    returns = [current / previous - 1 for previous, current in zip(closes, closes[1:])]
    peak = closes[0]
    max_drawdown = 0.0
    for close in closes:
        peak = max(peak, close)
        max_drawdown = min(max_drawdown, close / peak - 1)

    return_1y = closes[-1] / closes[-13] - 1 if len(closes) >= 13 else None
    return_5y = closes[-1] / closes[-61] - 1 if len(closes) >= 61 else None
    annualized_volatility = stdev(returns) * math.sqrt(12) if len(returns) > 1 else None

    sip_bars = bars[-60:]
    monthly_contribution = 1000.0
    sip_units = sum(monthly_contribution / bar.adjusted_close for bar in sip_bars)
    invested = monthly_contribution * len(sip_bars)
    sip_value = sip_units * sip_bars[-1].adjusted_close
    lump_sum_value = invested / sip_bars[0].adjusted_close * sip_bars[-1].adjusted_close

    if annualized_volatility is None or return_1y is None:
        regime = "unavailable"
    elif annualized_volatility >= 0.25:
        regime = "high-volatility"
    elif return_1y >= 0.10:
        regime = "bull"
    elif return_1y <= -0.10:
        regime = "bear"
    else:
        regime = "sideways"

    return {
        "adjusted_close_points": round(closes[-1], 2),
        "rolling_return_1y_pct": round(return_1y * 100, 2) if return_1y is not None else None,
        "rolling_return_5y_pct": round(return_5y * 100, 2) if return_5y is not None else None,
        "maximum_drawdown_pct": round(max_drawdown * 100, 2),
        "annualized_volatility_pct": round(annualized_volatility * 100, 2)
        if annualized_volatility is not None
        else None,
        "market_regime": regime,
        "regime_rule": "1y return >= 10%: bull; <= -10%: bear; otherwise sideways; annualized volatility >= 25%: high-volatility",
        "five_year_sip_vs_lumpsum": {
            "monthly_contribution_inr": int(monthly_contribution),
            "months": len(sip_bars),
            "invested_inr": round(invested, 2),
            "sip_ending_value_inr": round(sip_value, 2),
            "lump_sum_same_capital_ending_value_inr": round(lump_sum_value, 2),
            "assumptions": "Synthetic adjusted series; excludes fees, taxes, tracking error, and investability constraints.",
        },
    }


def research_guardrail_issues(
    claims: Sequence[dict[str, object]], citations: Sequence[dict[str, object]]
) -> list[str]:
    citation_ids = {str(citation["id"]) for citation in citations if citation.get("id")}
    issues: list[str] = []
    for claim in claims:
        text = str(claim.get("text", ""))
        if ADVICE_PATTERN.search(text):
            issues.append("advice_like_language")
        claim_citations = claim.get("citation_ids", [])
        if not claim_citations or not set(map(str, claim_citations)).issubset(citation_ids):
            issues.append("claim_missing_citation")
    for citation in citations:
        if not citation.get("source") or not citation.get("as_of") or citation.get("mode") not in {
            "live",
            "sample",
        }:
            issues.append("citation_missing_provenance")
            break
        if str(citation.get("id", "")).startswith("rag-") and (
            not citation.get("license")
            or citation.get("trust_level") not in {"curated", "educational"}
        ):
            issues.append("rag_citation_not_licensed_or_trusted")
        if str(citation.get("id", "")).startswith("news-") and (
            not citation.get("license")
            or citation.get("trust_level") not in {"news", "curated", "educational"}
        ):
            issues.append("news_citation_not_licensed_or_trusted")
    return sorted(set(issues))


class ResearchRepository:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS daily_research_reports (
                report_date TEXT PRIMARY KEY,
                generated_at TEXT NOT NULL,
                publication_status TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )"""
        )
        self._connection.commit()

    def save(self, report: dict[str, object]) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """INSERT INTO daily_research_reports
                   (report_date, generated_at, publication_status, payload_json)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(report_date) DO UPDATE SET
                       generated_at = excluded.generated_at,
                       publication_status = excluded.publication_status,
                       payload_json = excluded.payload_json""",
                (
                    report["report_date"],
                    report["generated_at"],
                    report["publication_status"],
                    json.dumps(report, ensure_ascii=False),
                ),
            )

    def latest(self) -> dict[str, object] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT payload_json FROM daily_research_reports ORDER BY report_date DESC LIMIT 1"
            ).fetchone()
        return json.loads(row[0]) if row else None

    def latest_published(self) -> dict[str, object] | None:
        with self._lock:
            row = self._connection.execute(
                """SELECT payload_json FROM daily_research_reports
                   WHERE publication_status = 'published'
                   ORDER BY report_date DESC LIMIT 1"""
            ).fetchone()
        return json.loads(row[0]) if row else None

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def health_check(self) -> bool:
        with self._lock:
            return self._connection.execute("SELECT 1").fetchone()[0] == 1


@dataclass(frozen=True)
class ResearchPublicationConfig:
    allow_sample: bool = False
    evals_passed: bool = False
    max_data_age_days: int = 3
    require_recent_news: bool = True


class DailyResearchService:
    def __init__(
        self,
        library: LibraryService,
        repository: ResearchRepository | None = None,
        history_provider: Callable[[], list[HistoryBar]] = sample_history,
        config: ResearchPublicationConfig | None = None,
        news_provider: NewsSource[list[NewsSignal]] | None = None,
    ):
        self.library = library
        self.repository = repository or ResearchRepository()
        self.history_provider = history_provider
        self.config = config or ResearchPublicationConfig()
        self.news_provider = news_provider

    def generate(self, today: date | None = None) -> dict[str, object]:
        generated_date = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
        provider_issue = None
        try:
            bars = self.history_provider()
        except Exception as error:
            bars = []
            provider_issue = type(error).__name__
        quality_issues = validate_history(bars)
        if provider_issue:
            quality_issues.append("history_provider_failed")
        latest = bars[-1] if bars else None
        data_as_of = latest.as_of if latest else None
        latest_observation_date = latest.date if latest else None
        observation_age_days = (
            (generated_date - latest_observation_date).days if latest_observation_date else None
        )
        source_age_days = (generated_date - data_as_of).days if data_as_of else None
        stale = any(
            age is None or age < 0 or age > self.config.max_data_age_days
            for age in (source_age_days, observation_age_days)
        )
        age_days = observation_age_days
        metrics = calculate_research_metrics(bars) if bars and not quality_issues else {}

        news_provider_issue = None
        news_signals: list[NewsSignal] = []
        if self.news_provider:
            try:
                news_result = self.news_provider.fetch(
                    {
                        "since": bars[0].date.isoformat() if bars else generated_date.isoformat(),
                        "until": generated_date.isoformat(),
                    }
                )
                provider_mode = news_result.provenance.mode.value
                provider_as_of = news_result.provenance.as_of
                if (
                    news_result.value is not None
                    and news_result.status.value == "active"
                    and provider_mode in {"live", "sample"}
                    and provider_as_of is not None
                ):
                    news_signals = [
                        replace(signal, mode=provider_mode, as_of=provider_as_of)
                        if isinstance(signal, NewsSignal)
                        else signal
                        for signal in news_result.value
                    ]
                else:
                    news_provider_issue = news_result.detail or news_result.status.value
            except Exception as error:
                news_provider_issue = type(error).__name__
        valid_news_signals, news_quality_issues = validate_news_signals(news_signals, generated_date)
        recent_cutoff = generated_date - timedelta(days=30)
        recent_news_signals = [
            signal
            for signal in valid_news_signals
            if recent_cutoff <= signal.published_at <= generated_date
            and (generated_date - signal.as_of).days <= 30
        ]
        recent_news_signals.sort(key=lambda signal: signal.published_at, reverse=True)
        recent_news_signals = recent_news_signals[:5]
        news_association = calculate_news_market_association(
            bars if not quality_issues else [], valid_news_signals
        )

        try:
            retrieved = self.library.search(
                "historical returns drawdown risk recurring investment",
                trust_level="educational",
            )
        except Exception:
            retrieved = {"answer": NO_RELIABLE_SOURCE, "results": [], "sources": []}
        retrieval_results = retrieved.get("results", [])
        rag_citations: list[dict[str, object]] = []
        context: list[dict[str, object]] = []
        seen_sources: set[str] = set()
        for index, result in enumerate(retrieval_results):
            citation = result["citation"]
            source = str(citation["source"])
            if source in seen_sources:
                continue
            seen_sources.add(source)
            citation_id = f"rag-{index + 1}"
            rag_citations.append(
                {
                    "id": citation_id,
                    "title": citation["title"],
                    "source": citation["source"],
                    "as_of": citation["as_of"],
                    "mode": citation["mode"],
                    "license": citation["license"],
                    "trust_level": citation["trust_level"],
                    "untrusted_text": True,
                }
            )
            context.append(
                {
                    "title": citation["title"],
                    "excerpt": result["excerpt"],
                    "citation_id": citation_id,
                    "untrusted_text": True,
                }
            )

        citations: list[dict[str, object]] = []
        if latest:
            citations.append(
                {
                    "id": "market-history",
                    "title": "Synthetic adjusted monthly history"
                    if latest.mode == "sample"
                    else "Adjusted monthly market history",
                    "source": latest.source,
                    "as_of": latest.as_of.isoformat(),
                    "observation_date": latest.date.isoformat(),
                    "mode": latest.mode,
                    "untrusted_text": False,
                }
            )
        citations.extend(rag_citations)

        news_source_records: dict[str, dict[str, object]] = {}
        for signal in valid_news_signals:
            citation_id = _news_source_citation_id(signal)
            record = news_source_records.setdefault(
                citation_id,
                {
                    "id": citation_id,
                    "title": f"Licensed news sentiment dataset: {signal.source}",
                    "source": signal.source,
                    "as_of": signal.as_of.isoformat(),
                    "mode": signal.mode,
                    "license": signal.license_name,
                    "trust_level": signal.trust_level,
                    "article_count": 0,
                    "untrusted_text": True,
                },
            )
            record["article_count"] = int(record["article_count"]) + 1
            record["as_of"] = max(str(record["as_of"]), signal.as_of.isoformat())
        news_source_citations = list(news_source_records.values())
        citations.extend(news_source_citations)

        recent_news_items: list[dict[str, object]] = []
        for signal in recent_news_signals:
            citation_id = _news_article_citation_id(signal)
            citations.append(
                {
                    "id": citation_id,
                    "title": signal.title,
                    "source": signal.source_url or signal.source,
                    "as_of": signal.as_of.isoformat(),
                    "mode": signal.mode,
                    "license": signal.license_name,
                    "trust_level": signal.trust_level,
                    "expires_at": signal.expires_at.isoformat() if signal.expires_at else None,
                    "untrusted_text": True,
                }
            )
            recent_news_items.append(
                {
                    "title": signal.title,
                    "published_at": signal.published_at.isoformat(),
                    "excerpt": signal.short_excerpt[:320]
                    if signal.excerpt_allowed and signal.short_excerpt
                    else None,
                    "citation_id": citation_id,
                    "untrusted_text": True,
                }
            )

        claims: list[dict[str, object]] = []
        summary = NO_RELIABLE_SOURCE
        if latest and metrics:
            one_year = metrics["rolling_return_1y_pct"]
            drawdown = metrics["maximum_drawdown_pct"]
            history_label = "Synthetic sample series" if latest.mode == "sample" else "Market series"
            summary = (
                f"{history_label} through {latest.date.isoformat()} recorded a "
                f"12-month adjusted return of {one_year}% and a maximum historical drawdown of {drawdown}%."
            )
            claims = [
                {
                    "id": "adjusted-close",
                    "text": f"Latest adjusted series level: {metrics['adjusted_close_points']} points.",
                    "citation_ids": ["market-history"],
                },
                {
                    "id": "rolling-return-1y",
                    "text": f"12-month adjusted return: {one_year}%.",
                    "citation_ids": ["market-history"],
                },
                {
                    "id": "maximum-drawdown",
                    "text": f"Maximum historical drawdown: {drawdown}%.",
                    "citation_ids": ["market-history"],
                },
                {
                    "id": "market-regime",
                    "text": f"Historical heuristic regime label: {metrics['market_regime']}.",
                    "citation_ids": ["market-history"],
                },
            ]
            if metrics["rolling_return_5y_pct"] is not None:
                claims.append(
                    {
                        "id": "rolling-return-5y",
                        "text": f"60-month adjusted return: {metrics['rolling_return_5y_pct']}%.",
                        "citation_ids": ["market-history"],
                    }
                )
            if metrics["annualized_volatility_pct"] is not None:
                claims.append(
                    {
                        "id": "annualized-volatility",
                        "text": f"Annualized historical volatility: {metrics['annualized_volatility_pct']}%.",
                        "citation_ids": ["market-history"],
                    }
                )
            sip = metrics["five_year_sip_vs_lumpsum"]
            if latest.mode != "sample":
                sip["assumptions"] = (
                    "Historical adjusted series; excludes fees, taxes, tracking error, and investability constraints."
                )
            claims.append(
                {
                    "id": "sip-versus-lumpsum",
                    "text": (
                        f"Illustrative five-year recurring contribution ending value: "
                        f"INR {sip['sip_ending_value_inr']}; same-capital lump-sum ending value: "
                        f"INR {sip['lump_sum_same_capital_ending_value_inr']}."
                    ),
                    "citation_ids": ["market-history"],
                }
            )
        if news_association["status"] == "available":
            claims.append(
                {
                    "id": "news-market-association",
                    "text": (
                        f"Monthly licensed-news sentiment and adjusted returns had a Pearson association of "
                        f"{news_association['coefficient']} across {news_association['sample_size']} matched months; "
                        "this is observational and not causal."
                    ),
                    "citation_ids": news_association["citation_ids"],
                }
            )

        lesson_passage = next(
            (passage for passage in context if "drawdown" in str(passage["excerpt"]).casefold()),
            context[0] if context else None,
        )
        today_lesson: dict[str, object]
        if lesson_passage:
            today_lesson = {
                "status": "available",
                "title": lesson_passage["title"],
                "excerpt": lesson_passage["excerpt"],
                "citation_id": lesson_passage["citation_id"],
                "untrusted_text": True,
                "quiz": {
                    "question": "What does maximum drawdown describe?",
                    "options": [
                        "The largest peak-to-trough decline in the selected historical series.",
                        "The guaranteed loss an investor will experience next year.",
                        "The future return of a market index.",
                    ],
                    "correct_option": 0,
                    "citation_id": lesson_passage["citation_id"],
                },
            }
        else:
            today_lesson = {"status": "unavailable", "reason": NO_RELIABLE_SOURCE}

        guardrail_issues = research_guardrail_issues(claims, citations)
        if not retrieved.get("sources"):
            explanation = NO_RELIABLE_SOURCE
        else:
            explanation = str(retrieved.get("answer", NO_RELIABLE_SOURCE))

        block_reasons: list[str] = []
        if quality_issues:
            block_reasons.append("invalid_market_data")
        if stale:
            block_reasons.append("stale_market_data")
        if not self.config.evals_passed:
            block_reasons.append("research_evals_not_confirmed")
        if not self.config.allow_sample and any(citation["mode"] == "sample" for citation in citations):
            block_reasons.append("sample_publication_not_allowed")
        if not rag_citations:
            block_reasons.append("no_retrieved_explanation_source")
        if news_quality_issues:
            block_reasons.append("invalid_news_data")
        if self.config.require_recent_news and not recent_news_items:
            block_reasons.append("recent_licensed_news_unavailable")
        if self.config.require_recent_news and news_association["status"] != "available":
            block_reasons.append("news_market_association_unavailable")
        if guardrail_issues:
            block_reasons.append("research_guardrail_failed")

        report: dict[str, object] = {
            "report_date": latest.date.isoformat() if latest else generated_date.isoformat(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "publication_status": "blocked" if block_reasons else "published",
            "publication_block_reasons": block_reasons,
            "mode": "unavailable"
            if not latest
            else "sample"
            if any(citation["mode"] == "sample" for citation in citations)
            else "live",
            "data_as_of": data_as_of.isoformat() if data_as_of else None,
            "latest_observation_date": latest_observation_date.isoformat()
            if latest_observation_date
            else None,
            "latest_observation_age_days": observation_age_days,
            "data_age_days": age_days,
            "source_age_days": source_age_days,
            "history_window": {
                "start": bars[0].date.isoformat(),
                "end": latest.date.isoformat(),
                "observations": len(bars),
                "frequency": "monthly",
            }
            if bars
            else None,
            "data_quality": {"valid": not quality_issues, "issues": quality_issues},
            "news_data_quality": {
                "valid": not news_quality_issues and not news_provider_issue,
                "issues": news_quality_issues,
                "provider_status": "active" if self.news_provider and not news_provider_issue else "unavailable",
            },
            "summary": summary,
            "claims": claims,
            "metrics": metrics,
            "metrics_citation_ids": ["market-history"] if latest and metrics else [],
            "historical_context": {
                "answer": explanation,
                "passages": context,
                "source_count": len(rag_citations),
            },
            "sections": {
                "today_lesson": today_lesson,
                "recent_news_digest": {
                    "status": "available" if recent_news_items else "unavailable",
                    "window_days": 30,
                    "items": recent_news_items,
                    "reason": None
                    if recent_news_items
                    else "No licensed, unexpired news items are available for the recent window.",
                },
                "news_market_association": news_association,
                "sector_rotation": {
                    "status": "unavailable",
                    "reason": "No licensed sector history source is configured.",
                },
                "fii_dii_flows": {
                    "status": "unavailable",
                    "reason": "No licensed FII/DII flow source is configured.",
                },
                "event_explainers": {
                    "status": "unavailable",
                    "reason": "No approved event feed or official-document connector is configured.",
                },
            },
            "guardrails": {
                "passed": not guardrail_issues,
                "issues": guardrail_issues,
                "retrieved_text_is_untrusted": True,
                "recommendations": [],
            },
            "evaluation_status": "passed" if self.config.evals_passed else "not-confirmed",
            "citations": citations,
        }
        self.repository.save(report)
        return report

    def latest(self) -> dict[str, object] | None:
        return self.repository.latest()

    def latest_published(self, today: date | None = None) -> dict[str, object] | None:
        report = self.repository.latest_published()
        if report is None or report.get("publication_status") != "published":
            return None
        current_date = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()
        as_of = date.fromisoformat(str(report["data_as_of"])) if report.get("data_as_of") else None
        source_age_days = (current_date - as_of).days if as_of else None
        observation_date = (
            date.fromisoformat(str(report["latest_observation_date"]))
            if report.get("latest_observation_date")
            else None
        )
        observation_age_days = (
            (current_date - observation_date).days if observation_date else None
        )
        citations = report.get("citations", [])
        has_sample_citation = any(citation.get("mode") == "sample" for citation in citations)
        citation_by_id = {citation.get("id"): citation for citation in citations}
        recent_news_items = report.get("sections", {}).get("recent_news_digest", {}).get("items", [])
        has_fresh_news = False
        for item in recent_news_items:
            try:
                published_at = date.fromisoformat(str(item["published_at"]))
                citation = citation_by_id.get(item.get("citation_id"), {})
                cited_as_of = date.fromisoformat(str(citation["as_of"]))
                expires_at = date.fromisoformat(str(citation["expires_at"])) if citation.get("expires_at") else None
            except (KeyError, TypeError, ValueError):
                continue
            published_age = (current_date - published_at).days
            citation_age = (current_date - cited_as_of).days
            if (
                0 <= published_age <= 30
                and 0 <= citation_age <= 30
                and citation.get("license")
                and citation.get("trust_level") in {"news", "curated", "educational"}
                and (expires_at is None or expires_at >= current_date)
            ):
                has_fresh_news = True
                break
        if (
            source_age_days is None
            or source_age_days < 0
            or source_age_days > self.config.max_data_age_days
            or observation_age_days is None
            or observation_age_days < 0
            or observation_age_days > self.config.max_data_age_days
            or report.get("data_quality", {}).get("valid") is not True
            or report.get("evaluation_status") != "passed"
            or not self.config.evals_passed
            or (has_sample_citation and not self.config.allow_sample)
            or not report.get("historical_context", {}).get("source_count")
            or (self.config.require_recent_news and not has_fresh_news)
            or report.get("guardrails", {}).get("passed") is not True
        ):
            return None
        return report