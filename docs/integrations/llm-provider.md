# Learning AI Generation

- Provider: optional self-hosted `AI_systems` RAG sidecar using pinned local Transformers models; no external LLM provider is called for prompts or excerpts.
- Adapter and mode: private HTTP service-to-service endpoint, disabled in the default Compose deployment.
- Access: Rbuta signs short-lived RS256 tokens with a dedicated key; the sidecar verifies a mounted public key and requires the `rbuta-ai-gateway` group.
- Data boundary: Rbuta searches only active sources with recorded rights confirmation, then sends at most five bounded excerpts and citation metadata. The sidecar cannot fetch URLs or choose sources for this pathway.
- Output contract: generated answer citations must refer to supplied evidence IDs and sources. Rbuta validates the returned IDs again and falls back to retrieval-only output on timeout, service failure, or invalid citations.
- Privacy: model processing is local to the configured deployment. Prompts and generated answers are not persisted by the sidecar. Learners must accept the current privacy notice before their excerpts are sent.
- Model artifacts: the sidecar downloads pinned model revisions on first startup unless the cache is pre-populated. Production deployments should review model licenses, pre-stage the artifacts, disable outbound model downloads, and follow the AI integration runbook.
- Enable checklist: protect the private key in a secret manager, deploy behind a private network/TLS boundary, test citation and abstention behavior, monitor readiness/latency, and roll out gradually with a rollback plan.