# Push Notifications

- Port: `PushProvider`; adapter and mode: unavailable, pending provider review.
- Access needed: platform project credentials and user permission. No credentials are committed.
- Endpoint and authentication: not configured; push delivery is inactive in Phase 1.
- License and terms: review platform policies and user-consent requirements.
- Schema mapping: opaque recipient token, notification category, payload, delivery result, source, and mode; do not include private financial data by default.
- Sample fixture location: non-delivery result in `PORT_FIXTURES["PushProvider"]` in `services/api/integrations.py`; no notification is sent.
- Enable checklist: implement provider mapping, consent/unsubscribe controls, contract tests, and staging smoke tests before gradual rollout.