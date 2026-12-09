# Speech Provider

- Port: `SpeechProvider`; adapter and mode: unavailable, pending provider review.
- Access needed: provider approval and environment-only credentials if required.
- Endpoint and authentication: not configured; speech input/output is not active in Phase 1.
- License and terms: review audio processing, retention, and consent terms.
- Schema mapping: language, audio format, transcript or audio response, timestamps, source, and mode.
- Sample fixture location: empty synthetic transcript/audio result in `PORT_FIXTURES["SpeechProvider"]` in `services/api/integrations.py`; no audio is processed.
- Enable checklist: implement a provider adapter, add consent/privacy controls, pass contract tests, and evaluate supported languages.