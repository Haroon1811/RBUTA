# Enabling Real Sources

Use this runbook for any market-data or content connector. Never bypass access controls, robots.txt, terms, or licensing restrictions. A source must remain `pending-access` and use its fixture adapter until approval and contract checks are complete.

## Readiness Checklist

- Confirm written access, license, retention, display, and redistribution rights for the exact data and intended users.
- Assign a source owner and document endpoint, authentication, rate limits, timezone, units, freshness expectations, fallback chain, and incident contact.
- Add one vendor-specific adapter behind the existing port; keep vendor SDK and URL mapping inside that adapter.
- Map all responses into normalized schemas with source, mode, as-of time, units, and status.
- Add permitted fixtures and verify the unavailable and fixture adapters remain usable without credentials or network access.
- Store credentials only in the secret manager or environment; never commit them or place them in fixtures.
- Update `/integrations/registry.yaml` and the source page under `/docs/integrations/`.
- Pass the shared adapter contract tests, all existing tests, and the complete eval suite without lowering thresholds or changing existing expected answers.

## Staging Rollout

1. Deploy with the source feature flag disabled and confirm the fixture path serves sample-mode records.
2. Provide credentials through the staging secret store and enable the flag only for an allow-listed operator or internal test cohort.
3. Run contract checks for schema, units, timezone, missing fields, stale data, rate limits, denied access, timeouts, and malformed responses.
4. Run live smoke tests against the approved account and permitted endpoints. Confirm source, mode, as-of time, freshness, and fallback labels at the API and UI.
5. Run all evals against the staging configuration, then verify the fixture fallback by simulating denied access and a timeout.
6. Increase the allow-list gradually while watching freshness, error rate, rate-limit responses, data-quality failures, and citation/provenance checks.
7. Update registry status and last health check only after the source passes the agreed observation window.

## Live Smoke Tests

- Verify one permitted response per supported schema and compare normalized units/timezone with the vendor's documented contract.
- Confirm no secrets appear in logs, API responses, analytics, or client bundles.
- Simulate 401/403, timeout, rate limit, stale response, and malformed data; the service must not crash or return those records as live.
- Confirm denied, blocked, or unlicensed content stays pending-access and the configured fixture/cache fallback is labeled `sample`.
- For document/transcript connectors, verify license metadata, source links, page/timestamp citations, excerpt limits, and that retrieved text is marked untrusted.

## Rollback

- Disable the source feature flag immediately if licensing is challenged, provenance is missing, validation/evals fail, data is stale, or error/rate-limit budgets are exceeded.
- Revert the registry to `pending-access` and route requests to the last-known-good cache or the port's fixture adapter.
- Revoke or rotate credentials if exposure is suspected; preserve incident evidence without logging source secrets or private user content.
- Stop publication of affected research or answers, invalidate cached outputs produced from the source, and rerun the full eval suite in fixture mode.
- Record the cause, affected time range, actions taken, and criteria required before a new staging attempt.