# AMFI Mutual Fund NAV

- Port: `MutualFundSource`; adapter and mode: unavailable, pending access.
- Access needed: review AMFI publication terms and permitted use before connecting.
- Endpoint and authentication: not configured; no requests are made.
- License and terms: source terms and redistribution rights must be confirmed.
- Schema mapping: normalized scheme identifier, NAV, currency, valuation date, source, mode, and as-of date.
- Sample fixture location: normalized synthetic NAV payload in `PORT_FIXTURES["MutualFundSource"]` in `services/api/integrations.py`; it is not AMFI data.
- Enable checklist: confirm terms, add a licensed adapter and fixtures, pass contract tests and evals, then smoke-test in staging.