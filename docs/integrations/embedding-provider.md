# Embedding Provider

- Port: `EmbeddingProvider`; configured adapter and mode: local hash fixture, sample. External embedding providers remain unavailable, pending provider review.
- Access needed: provider approval and environment-only credentials if required.
- Endpoint and authentication: not configured; embeddings are not generated in Phase 1.
- License and terms: confirm input-data retention and model-use terms.
- Schema mapping: vector dimensions, model identifier, language support, source, mode, and version.
- Sample fixture location: `PORT_FIXTURES["EmbeddingProvider"]` in `services/api/integrations.py`, a 256-dimensional zero vector for adapter contracts; it is not used as a retrieved document embedding.
- Local index adapter: `LocalHashEmbeddingAdapter` in `services/api/library.py` creates deterministic 256-dimensional hashed token/character features for sample-mode hybrid ranking. It is not a semantic model and must not be presented as one.
- Enable checklist: implement a licensed provider adapter behind `EmbeddingProvider`, define its vector model/dimension version, contract-test dimensions and failures, rebuild the index with a matching model, and evaluate retrieval before enabling it.