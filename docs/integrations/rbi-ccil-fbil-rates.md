# RBI, CCIL, and FBIL Rates

- Port: `RatesSource`; adapter and mode: unavailable, pending source review.
- Access needed: determine permitted official data channels and any credentials.
- Endpoint and authentication: not configured; no external requests are made.
- License and terms: terms for storage, display, and redistribution require review.
- Schema mapping: normalized instrument, rate unit, observation date, timezone, source, mode, and as-of date.
- Sample fixture location: normalized synthetic rates payload in `PORT_FIXTURES["RatesSource"]` in `services/api/integrations.py`; it is not RBI, CCIL, or FBIL data.
- Enable checklist: approve source terms, implement mapping and freshness checks, pass contract tests, then stage and smoke-test.