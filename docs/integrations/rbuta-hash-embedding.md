# Rbuta Hash Embedding

- Port: `EmbeddingProvider`
- Adapter and mode: Local deterministic feature hashing; `sample`
- Status: Active
- Owner: `rbuta-ai`
- Access needed: None; computed locally by the API
- Endpoint and authentication: None
- License and terms: Rbuta-generated text features; not a third-party model
- Rate limits: None
- Schema mapping, including units and timezone: Input is UTF-8 text; output is a normalized 256-dimensional float vector
- Sample fixture location: `services/api/library.py` (`LocalHashEmbeddingAdapter`)
- Fallback chain: `unavailable`
- Health-check/freshness expectations: Deterministic output for the same text and implementation version; no external freshness check

This adapter is a lightweight lexical hashing mechanism, not a semantic embedding model. Similar meanings are not guaranteed to produce nearby vectors. Use it for local development and basic retrieval only; do not treat its results as evidence of semantic relevance.

## Enable This Source

No credentials or external service are required. If replacing it with a semantic provider, implement the `EmbeddingProvider` port, document licensing and retention terms, and run the shared adapter contract tests before enabling it.