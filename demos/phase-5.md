# Phase 5 Demo: Build

Build provides deterministic calculators, illustrative allocation examples, synthetic-history indicators and replay, cited retrieval, private learning challenges, and account-scoped paper trading. It does not provide investment advice, real quotes, broker integration, or real-money orders. The older provider research is preserved in [the market-data licensing gate](../docs/integrations/provider-licensing-gate.md).

## Start the API

Use the project dependencies and run the API from the repository root with one local database for account and Build state:

```sh
export RBUTA_LIBRARY_DB=./data/rbuta.sqlite3
export RBUTA_AUTH_DB=./data/rbuta.sqlite3
export RBUTA_RESEARCH_DB=./data/rbuta.sqlite3
uvicorn services.api.main:app --reload
```

The mobile app can be started from `apps/mobile` after setting `EXPO_PUBLIC_API_URL` to the reachable API URL:

```sh
npm run start
```

## Public sample tools

SIP and goal calculators accept assumptions and do not fetch market data:

```sh
curl -X POST http://127.0.0.1:8000/v1/calculator/sip \
	-H 'Content-Type: application/json' \
	-d '{"monthly_amount":1000,"annual_rate_percent":0,"months":12}'

curl -X POST http://127.0.0.1:8000/v1/build/calculators/goal \
	-H 'Content-Type: application/json' \
	-d '{"goal_amount":12000,"annual_rate_percent":0,"months":12}'
```

The expected SIP value is `12000`; the required monthly goal contribution is `1000`. Other calculator routes cover lump sums, inflation, retirement corpus, user-entered trade-charge assumptions, and user-entered tax assumptions.

Starter allocations and the sample-only indicator view carry explicit provenance:

```sh
curl http://127.0.0.1:8000/v1/build/portfolios
curl http://127.0.0.1:8000/v1/build/watchlist

curl -X POST http://127.0.0.1:8000/v1/build/plan \
	-H 'Content-Type: application/json' \
	-d '{"portfolio_id":"balanced-mix","amount":100000}'
```

Replay a synthetic monthly sample period. Its returned `synthetic` field is `true`, `mode` is `sample`, and the response names its source and as-of date:

```sh
curl -X POST http://127.0.0.1:8000/v1/build/scenario \
	-H 'Content-Type: application/json' \
	-d '{"amount":1000,"start":"2005-01-31","end":"2006-12-31","strategy":"monthly"}'
```

## Account-scoped practice

Register or sign in through **Me → Settings → Account and cited lessons** first. The returned bearer token is held in memory only. Use it for paper-account and private challenge requests:

```sh
curl http://127.0.0.1:8000/v1/build/paper \
	-H 'Authorization: Bearer <access-token>'

curl -X POST http://127.0.0.1:8000/v1/build/paper/orders \
	-H 'Authorization: Bearer <access-token>' \
	-H 'Content-Type: application/json' \
	-d '{"side":"buy","quantity":2}'

curl -X PUT http://127.0.0.1:8000/v1/build/challenges \
	-H 'Authorization: Bearer <access-token>' \
	-H 'Content-Type: application/json' \
	-d '{"challenge_id":"risk-checklist"}'
```

Paper trading starts with INR 100,000 virtual cash and accepts only the fictional `DEMO` instrument at the fixed INR 100 sample price as of 2025-01-01. Simulated orders use a disclosed 0.1% sample charge. There are no broker calls, current quotes, public rankings, or real transactions. Paper trades and challenge progress are included in account export and are deleted with the account.

In the app, these server tools are under **Me → Settings → Server calculators and challenges**, grouped into Plan, Replay, Paper, and Challenges. The main **Trade** and **Tools** tabs use the separate on-device simulator and work without the API. “Learn why” only returns retrieved passages and source metadata; if a reliable citation is unavailable it does not invent an explanation.

## Validation and boundaries

