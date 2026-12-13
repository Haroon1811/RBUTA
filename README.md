# Rbuta

Learn. Chart. Practise. Review. Improve.

Rbuta is a personal learning app for markets and trading. The Android app is offline-first: a structured curriculum with quizzes, simulated charts with indicators, multi-instrument paper trading, trading and investing calculators, a strategy lab, a trade journal, goals, and progress tracking all run on the phone. The optional FastAPI service adds rights-gated library intake, cited search, daily research drafts, and server accounts.

## Architecture

- `apps/mobile` — Expo / React Native app (Expo Router). Tabs: **Learn**, **Charts**, **Trade**, **Tools**, **Me**. On-device logic lives in `lib/`: `curriculum.ts` (lessons, quizzes, glossary, and linked historical case studies), `market.ts` (seeded simulator for fictional instruments, indicators, backtests), `paper.ts` (order engine and charge model), `finance.ts` (calculators), and `store.tsx` (AsyncStorage persistence). Server-backed screens live under `app/server/` and `app/admin-library.tsx` and are reached from **Me → Settings**.
- `services/api` — optional FastAPI service with SQLite storage (library, research, accounts, Build).
- `AI_systems` — optional self-hosted RAG service using pinned local embedding/generation models, with its own API and operational controls. For Rbuta learning, it receives only excerpts already retrieved from the rights-gated Rbuta library; model generation runs locally and is disabled in the default deployment. See [the AI integration runbook](docs/runbooks/ai-rag-integration.md).
- `.github/workflows/android-apk.yml` — signed release APK on `v*` tags; `ci.yml` runs Python tests, evals, and the mobile typecheck.

The offline learning path is organized into Beginner, Intermediate, Advanced, and Graduate stages. Graduate lessons introduce quantitative finance, Indian financial institutions, corporate finance, portfolio management, fixed income, risk, and an applied research capstone. This is a Rbuta-authored, master's-inspired self-study curriculum, not an accredited degree or an institute's official syllabus.

Phase 2 adds rights-gated manual library intake through `DocumentSource` and `TranscriptSource`, plus citation-bearing excerpt search. Phase 3 adds a deterministic daily research pipeline, RAG-grounded educational context, and publication gates. Phase 1 market history remains synthetic and stale, so reports are drafts unless fresh validated data and all gates are configured. No brokerage, real-money trading, paid AI keys, or live market data are used.

## Requirements

- Python 3.11+
- Node.js 20+
- npm

## Run

See [demos/phase-1.md](demos/phase-1.md) for exact commands and expected output. The API can be tested locally with `python3 -m pytest` and `python3 -m evals.run`.

See [demos/phase-2.md](demos/phase-2.md) for manual books/articles/transcript upload and search. Set `RBUTA_LIBRARY_ADMIN_TOKEN` in the environment to enable intake. Local runs default to `./data/rbuta.sqlite3`; set the relevant `RBUTA_*_DB` value to `:memory:` for ephemeral storage. The integration rollout procedure is in [docs/runbooks/enabling-real-sources.md](docs/runbooks/enabling-real-sources.md).

See [demos/phase-3.md](demos/phase-3.md) for generating a daily research draft, inspecting its citations, and verifying the publication block. The local worker can be invoked by an external post-market scheduler.

See [demos/phase-4.md](demos/phase-4.md) for account registration, privacy-notice acceptance, session handling, data export, and account deletion.

See [demos/phase-5.md](demos/phase-5.md) for Build calculators, illustrative allocations, synthetic-history replay, paper trading, and private challenges. Provider licensing findings and activation requirements are in [docs/integrations/provider-licensing-gate.md](docs/integrations/provider-licensing-gate.md). Live NSE/BSE/US feeds remain disabled pending vendor selection and written app-display rights.

The account, retrieval-learning, and operations demos linked below were written during an earlier temporary phase sequence; their filenames are retained as historical implementation notes and do not redefine the canonical roadmap phases.

See [demos/phase-6.md](demos/phase-6.md) for cited topic learning, account-scoped progress, export, and deletion. To enable local AI generation for cited lessons, follow [the AI integration runbook](docs/runbooks/ai-rag-integration.md); learners must accept the current privacy notice first.

See [docs/runbooks/local-container.md](docs/runbooks/local-container.md) for the loopback-bound, non-root Docker Compose setup and its production-readiness limits.

See [demos/phase-8.md](demos/phase-8.md) for dependency-free readiness probes and integrity-checked SQLite backup/restore.

The historical case-study sources, attribution, and data-use boundaries are listed in [docs/integrations/historical-research-cases.md](docs/integrations/historical-research-cases.md).

Official circular listing updates, offline caching, supported sources, and the refresh schedule are documented in [the curriculum updates runbook](docs/runbooks/curriculum-updates.md).

The mobile app needs no server. To use server features in development, start Expo with `EXPO_PUBLIC_API_URL` set to the API's reachable base URL, or enter it in **Me → Settings**. For a physical device, use the development machine's LAN address instead of `localhost`.

## Android APK

Push a `v*` tag (for example `v1.0.0`) to build a signed release APK and attach it to a GitHub Release. Download it on the phone and install; later tags install as updates. One-time signing-key setup, install steps, and updates are in the [phone install guide](docs/runbooks/android-apk.md).

## Safety and scope

- Market numbers in the API come from its validated synthetic fixture, and each response includes a source and as-of date. The mobile app's charts and paper trading use a separate on-device simulator of clearly fictional instruments; neither is real market data.
- The curriculum includes Rbuta-authored summaries of selected historical market episodes and published strategy research, with links to the original sources. Rbuta does not copy or redistribute those sources or their datasets; public availability does not imply a redistribution license. The app's simulator and backtests remain synthetic.
- Learning responses fail closed with “I don't have a reliable source” when no retrieved, cited source is available.
- Calculations are deterministic code, clearly illustrative, and do not recommend actions.
- History retains raw OHLC and a separately adjusted series. Synthetic split, bonus, dividend, and merger events are applied by code, with quality checks for duplicates, chronology, monthly gaps, OHLC bounds, positive prices, and as-of dates.
- Every declared integration port has a normalized synthetic fixture and shares real, fixture, and unavailable adapter contracts in `services/api/integrations.py`. The registry marks unlicensed or unconfigured connections as pending access; live mode requires explicit feature-flag and license confirmation and falls back to sample data.
- The app is educational only, is not SEBI-registered, and does not execute trades.
- The API does not yet include vendor-specific adapters, PostgreSQL/TimescaleDB, Redis/Celery, or pgvector. The optional AI sidecar generates explanations from supplied evidence but does not yet replicate library content into its own Chroma/Neo4j indexes or make the deployment production identity infrastructure.
- The library search endpoint returns cited excerpts only and does not fetch URLs. The authenticated learning pathway can optionally generate an explanation from those excerpts using the self-hosted AI sidecar. Manual content is indexed only when a license and rights attestation are supplied.
- Phase 3 calculations are deterministic code; explanation passages come from the licensed-source library. The 20-year market history is synthetic (2005-2024), not current verified market data. Recent financial news and monthly sentiment/return association remain unavailable until a licensed `NewsSource` adapter is configured; association is observational, not causal, and requires at least 12 overlapping months. Reports are not publicly served until data quality, freshness, citation, eval, recent-news, association, and sample-mode gates pass. Sector rotation and FII/DII data remain unavailable until licensed sources are configured.
- Phase 4 adds local accounts with PBKDF2 password verifiers, 24-hour opaque bearer sessions, a learner-only role, versioned privacy-notice acceptance, account export, and account deletion. Account deletion removes sessions as well. The shared licensed-source library is not user-owned and is not deleted with an account.
- SQLite files are not encrypted by the application. Account endpoints are a local/staging foundation, not production identity infrastructure: deploy behind HTTPS, add abuse controls and a reviewed privacy notice before public exposure. The existing library intake token remains a separate shared admin credential.

## Checks

```sh
python3 -m pytest
python3 -m evals.run
cd apps/mobile && npm ci && npx tsc --noEmit
```

Eval thresholds are defined in [evals/thresholds.yaml](evals/thresholds.yaml). Existing cases must remain in version control and thresholds must not be reduced to make a run pass.