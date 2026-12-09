# Licensed News

- Port: `NewsSource`; adapter and mode: unavailable, pending publisher agreement.
- Access needed: publisher-approved feed or licensed API credentials.
- Endpoint and authentication: not configured; no scraping is performed.
- License and terms: display, caching, excerpt, and expiration rights must be reviewed.
- Schema mapping: article identifier, publisher, URL, publication/expiry dates, language, excerpt rights, source, and mode.
- Sample fixture location: synthetic article metadata in `PORT_FIXTURES["NewsSource"]` in `services/api/integrations.py`; it is not publisher content.
- Enable checklist: confirm publisher rights, implement the adapter and expiry policy, pass contract tests, then stage and smoke-test.