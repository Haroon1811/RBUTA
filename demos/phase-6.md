# Phase 6 Demo: Grounded Learning and Progress

Phase 6 uses only retrieved, rights-confirmed library excerpts. It does not call an LLM or generate unsupported explanations. A lesson without a retrievable citation remains unavailable, and progress cannot be marked for it.

## Start the API and mobile app

Use the Phase 4 setup in [phase-4.md](phase-4.md) to start the API with a persistent SQLite path, then start Expo from `apps/mobile` with `EXPO_PUBLIC_API_URL` set, or enter the URL in **Me → Settings**.

The built-in **Learn** tab is separate: it uses the on-device curriculum and tracks progress locally without an account.

## Learner flow

1. Open **Me → Settings → Account and cited lessons** and read the current privacy notice.
2. Create an account with the displayed notice version, or sign in.
3. Search a topic. The API returns a short retrieved excerpt and source metadata, or the no-reliable-source response.
4. Mark a cited topic as started or completed. Progress is scoped to the signed-in account and appears in the account export.
5. Export account/session/progress metadata, sign out, or delete the account. Deletion removes the account's learning progress and sessions; shared library sources are unaffected.

The mobile app keeps the bearer token in memory only. Signing in again is required after an app restart. Password recovery, login rate limiting, and LLM-generated tutoring are not implemented. Account and lesson endpoints should remain local/staging until production identity, abuse controls, TLS, and the privacy/legal review are complete.

## API checks

```sh
curl -H 'Authorization: Bearer <access-token>' \
  'http://127.0.0.1:8000/v1/learn/pathway?topic=market%20risk'

curl -X PUT http://127.0.0.1:8000/v1/learn/progress \
  -H 'Authorization: Bearer <access-token>' \
  -H 'Content-Type: application/json' \
  -d '{"topic":"market risk","status":"completed"}'
```

The progress update returns `409` if retrieval has no cited source. The public `/v1/learn` endpoint retains its existing unavailable fallback and does not expose private progress.
