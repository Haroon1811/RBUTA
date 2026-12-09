# Phase 2 Demo

## Prerequisites

Python 3.11+. No paid API keys or external content access are used. Manual submissions require an admin token; use a throwaway local value for this demo.

## Start the API

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[test]'
export RBUTA_LIBRARY_ADMIN_TOKEN=local-demo-token
export RBUTA_LIBRARY_DB=:memory:
uvicorn services.api.main:app --reload
```

## Upload an authorized sample file

In another terminal:

```sh
curl -X PUT 'http://127.0.0.1:8000/v1/library/manual/book/file?title=Rbuta%20demo%20note&filename=sample-book.md&license_name=Project-authored%20demo%20text&rights_confirmed=true' \
  -H 'X-Library-Admin-Token: local-demo-token' \
  -H 'Content-Type: text/markdown' \
  --data-binary @demos/fixtures/sample-book.md
```

Expected response fields include `"status":"queued"`, `"mode":"unavailable"`, `"license_name":"Project-authored demo text"`, and an `as_of` timestamp. The content is not searchable until the queue is processed.

Process queued work with the local worker endpoint:

```sh
curl -X POST 'http://127.0.0.1:8000/v1/library/jobs/process' \
  -H 'X-Library-Admin-Token: local-demo-token'
```

The source is now active and searchable. For a separate worker process, set `RBUTA_LIBRARY_DB` to a persistent SQLite path shared with the API, then run `python3 -m services.api.worker`.

Search the approved document:

```sh
curl -s 'http://127.0.0.1:8000/v1/library/search?q=synthetic%20fixture%20citation'
```

Expected response: a short excerpt, `"confidence":"medium"`, and a `sources` entry containing title, source, license, as-of timestamp, `"mode":"live"`, and `"untrusted_text":true`.

Search supports source type, date range, trust level, and data mode filters. For example:

```sh
curl -s 'http://127.0.0.1:8000/v1/library/search?q=synthetic%20fixture&source_type=book&trust_level=educational&mode=live&date_from=2025-01-01'
```

## Register a pending YouTube transcript

```sh
curl -X POST http://127.0.0.1:8000/v1/library/manual \
  -H 'X-Library-Admin-Token: local-demo-token' \
  -H 'Content-Type: application/json' \
  -d '{"source_type":"transcript","title":"Transcript pending rights","source_url":"https://youtu.be/example123","rights_confirmed":false}'
```

Expected response: HTTP `202`, `"status":"pending-access"`, and `"mode":"unavailable"`. The URL is recorded but never fetched.

## Run tests and evals

```sh
python3 -m pytest
python3 -m evals.run
```

The eval runner enforces the category and pass-rate thresholds in `evals/thresholds.yaml`; Phase 2 currently requires all ten retrieval, rights, queue, and starter-catalog categories to pass.

## Retrieval and deployment scope

The local vector adapter uses deterministic hashed text features for offline demos; it is not a semantic embedding model. Production semantic retrieval requires an approved `EmbeddingProvider` implementation, compatible model/version metadata, and the relevant service credentials. SQLite is the sample catalog and queue backend; use a persistent shared database for a separate worker, and replace it with a managed queue/database before multi-instance production deployment. Keep the admin API behind HTTPS and a secret manager in deployed environments.