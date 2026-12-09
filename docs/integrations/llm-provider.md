# LLM Provider

- Port: `LLMProvider`; adapter and mode: unavailable, pending provider and policy review.
- Access needed: provider approval and a secret supplied only through environment configuration.
- Endpoint and authentication: not configured; no model calls occur in Phase 1.
- License and terms: review provider terms, privacy, retention, and training policies before enablement.
- Schema mapping: typed request/response, token usage, safety outcome, provenance, and explicit source/tool references.
- Sample fixture location: safe fallback is the fixed educational response in `services/api/main.py`; adapter contract is in `services/api/integrations.py`.
- Enable checklist: add a provider-specific adapter, secret handling, guardrails and evals, contract tests, staging smoke tests, and gradual rollout.