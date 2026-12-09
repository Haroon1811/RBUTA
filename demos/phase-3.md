# Phase 3 Demo: Daily Research

## Prerequisites

Python 3.11+ and the project test dependencies. This demo uses only Rbuta-authored sample learning passages and a synthetic adjusted history fixture. It does not call an LLM or external market/content source.

## Start the API with persistent local storage

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[test]'
export RBUTA_LIBRARY_ADMIN_TOKEN=local-demo-token
export RBUTA_LIBRARY_DB=/tmp/rbuta-phase3.sqlite
export RBUTA_RESEARCH_DB=/tmp/rbuta-phase3.sqlite
export RBUTA_ALLOW_SAMPLE_RESEARCH=false
export RBUTA_RESEARCH_EVALS_PASSED=false
uvicorn services.api.main:app --reload
```

## Generate and inspect a report draft

In another terminal:

```sh
curl -X POST http://127.0.0.1:8000/v1/research/daily/generate \
  -H 'X-Library-Admin-Token: local-demo-token'
```

The response contains deterministic adjusted-return, drawdown, volatility, regime, and SIP-versus-lump-sum calculations; a `market-history` citation; and educational passages with citations and `untrusted_text: true`. Sector rotation and FII/DII sections report `unavailable` because no licensed source is configured.

## History, news, and market association

The history window is 240 synthetic monthly observations from 2005-01-31 through 2024-12-31. It is a 20-year demonstration fixture, not verified historical market data and not current as of today. Reports expose both the provider snapshot `data_as_of` and the final historical observation date.

No live financial-news provider is configured. The `NewsSource` port accepts dated sentiment records with publisher, license, trust, and adapter provenance. Do not scrape publisher sites or use the synthetic news fixture as real news. Until an approved licensed adapter is configured, the recent digest and market association say `unavailable` rather than inventing headlines or correlation results.

When licensed signals are available, the digest covers the most recent 30 days and includes excerpts only when excerpt rights are explicitly allowed. The association compares monthly mean news sentiment with adjusted monthly market returns, requires at least 12 overlapping months, and cites both the news and market datasets. It is observational, not causal, and not a forecast. `RBUTA_REQUIRE_RECENT_NEWS` defaults to `true` and requires both recent headlines and an available 12-month association for publication; disabling that gate does not create news data.

The report is expected to have `publication_status: blocked`: the sample history is stale, sample publishing is disabled, and eval success is not configured. This is the intended fail-closed result. Inspect the persisted draft with:

```sh
curl http://127.0.0.1:8000/v1/research/daily/preview \
  -H 'X-Library-Admin-Token: local-demo-token'
```

The public endpoint serves only approved reports, so this should return HTTP `404`:

```sh
curl -i http://127.0.0.1:8000/v1/research/daily
```

In the app, **Me → Settings → Daily research** uses that public endpoint and displays a no-approved-report state until all publication gates pass.

## Schedule the daily worker

Run the standalone worker after the market close from a scheduler using the same persistent database paths and environment. For example, schedule `python3 -m services.api.research_worker` at 15:45 Asia/Kolkata on trading days. Add an exchange holiday calendar before production scheduling; this local worker does not infer holidays.

Publication requires valid fresh data, retrieved licensed context, passing Phase 3 evals, recent licensed news by default, and explicit sample-mode permission when applicable. Enabling sample publication does not bypass freshness, data-quality, citation, or eval gates. A live provider and approved content licenses are not part of this phase.

## Tests and evals

```sh
python3 -m pytest
python3 -m evals.run
```

Phase 3 adds required eval categories for computed-claim citations, RAG grounding, low-evidence refusal, staleness, sample/eval publication gates, news provenance and market association, unavailable data disclosure, unsafe advice language, and invalid-data blocking. Thresholds remain at 100% in `evals/thresholds.yaml`.