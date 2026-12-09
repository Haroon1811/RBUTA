# Rbuta Synthetic Market History

- Port: `MarketDataProvider`
- Adapter and mode: fixture, sample
- Status: active; the records are generated for education and are not real securities or market observations.
- Access needed: none. This source makes no network requests.
- Endpoint and authentication: none.
- License and terms: generated synthetic values; do not describe them as live, exchange, or investment data.
- Schema mapping: normalized monthly OHLC bars with raw and corporate-action-adjusted values, `source`, `mode`, and `as_of` fields.
- Fixture location: `services/api/history.py`.
- Fallback: live-provider pending access falls back to this fixture; the unavailable adapter returns a typed pending-access result.

## Enable a real source

Obtain written data rights and credentials, implement a vendor-specific adapter behind `MarketDataProvider`, map vendor values into the normalized schema, and pass the shared adapter contract tests. Add a registry entry and source-specific documentation, refresh permitted fixtures, enable the feature flag in staging, run all tests and evals plus a live smoke test, then roll out gradually. Never scrape or bypass access controls.