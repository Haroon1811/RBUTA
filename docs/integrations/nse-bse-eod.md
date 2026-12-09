# NSE/BSE End-of-Day Data

- Port: `EndOfDayDataSource`; adapter and mode: unavailable, pending exchange access.
- Access needed: approved exchange data access and credentials where required. No restricted endpoint is called.
- Endpoint and authentication: vendor/exchange adapter configuration is pending.
- License and terms: exchange redistribution and retention terms require review.
- Schema mapping: normalized daily OHLCV, exchange, symbol, currency, timezone, source, mode, and as-of date.
- Sample fixture location: normalized synthetic OHLCV payload in `PORT_FIXTURES["EndOfDayDataSource"]` in `services/api/integrations.py`; it is not exchange data.
- Enable checklist: confirm rights, implement mappings, pass contract tests, add permitted fixtures, then stage and smoke-test.