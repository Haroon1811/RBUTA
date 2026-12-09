# Phase 1 Demo

## Prerequisites

Python 3.11+, Node.js 20+, and npm. No paid keys or external services are required.

## Start the API

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[test]'
uvicorn services.api.main:app --reload
```

In another terminal, confirm the synthetic fixture has provenance:

```sh
curl http://127.0.0.1:8000/v1/market/demo
```

Expected fields include `"symbol":"DEMO"`, `"synthetic":true`, `"mode":"sample"`, a `source`, and `"as_of":"2025-01-01"`.

Check the historical backfill and quality status:

```sh
curl -s http://127.0.0.1:8000/v1/market/history | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["bars"]), d["bars"][0]["date"], d["bars"][-1]["date"], d["mode"], d["data_quality"])'
```

Expected output:

```text
240 2005-01-31 2024-12-31 sample {'valid': True, 'issues': []}
```

Check provider status. The sample source should be active; real market-data access is pending licensing and vendor configuration:

```sh
curl -s http://127.0.0.1:8000/v1/integrations/market-data
```

Expected fields include `"available":true`, `"mode":"sample"`, `"status":"active"`, and `"as_of":"2025-01-01"`.

## Run checks

```sh
python3 -m pytest
python3 -m evals.run
```

Expected test summary: `35 passed`.

Expected eval summaries: `Phase 1 evals: 12/12 passed (100%)` and `Phase 2 evals: 7/7 passed (100%)`.

## Start the mobile app

```sh
cd apps/mobile
npm install
npm run web
```

Open the Expo URL printed by the command. The Learn, Charts, Trade, Tools, and Me tabs work without the API. To use server screens, set `EXPO_PUBLIC_API_URL` to `http://127.0.0.1:8000` before starting, or enter it in **Me → Settings**; for a physical device, use the development machine's LAN IP.