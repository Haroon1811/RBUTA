# Self-Hosted Learning AI

Rbuta can optionally use the `AI_systems` service to generate explanations for topics found in its licensed-source library. The default deployment remains retrieval-only. Rbuta remains the source of truth for rights checks and retrieval; the AI service receives only the retrieved excerpts and returns an answer with source IDs. Model inference runs locally in the AI container, not through an external LLM API.

## Prerequisites

- Docker Compose v2 and enough disk/RAM for the pinned Transformers models, Chroma data, and Neo4j.
- An RSA key pair dedicated to the Rbuta-to-AI service identity.
- A strong Neo4j password in the root `.env` file.
- At least one active library source with a license name and rights confirmation. The AI path does not use arbitrary URLs or unlicensed documents.

Create the key files locally and keep them out of source control:

```powershell
New-Item -ItemType Directory -Force secrets
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out secrets/rbuta-ai-private.pem
openssl pkey -in secrets/rbuta-ai-private.pem -pubout -out secrets/rbuta-ai-public.pem
```

Restrict access to the private key. The Compose overlay mounts the private key only into the Rbuta API and the public key only into the AI service. Never copy the private key into the mobile app, image, logs, or repository.

## Start The Stack

Copy `.env.example` to `.env`, set a unique `NEO4J_PASSWORD`, and set the key paths if you used different filenames. Start the optional services with:

```powershell
docker compose -f docker-compose.yml -f docker-compose.ai.yml up --build
```

The AI sidecar and Neo4j have no published host ports. The API talks to the sidecar over the Compose network. On first startup, the AI image installs its pinned dependencies and downloads the pinned local model artifacts; first readiness can take several minutes. Model weights are cached in a named volume. No question or retrieved excerpt is sent to a model provider, although first-time artifact downloads require outbound access to the model host.

The API uses the AI service only when `RBUTA_AI_BASE_URL` is configured by the overlay and the account has accepted the current privacy-notice version. Existing learners see the updated notice under **Me → Understand** and must accept it. If the sidecar is not configured, not ready, times out, or returns invalid citations, the pathway falls back to its existing retrieval-only response.

## Content And Verification

1. Add content through the existing library admin flow and confirm its license and rights before indexing.
2. Verify it appears in `/v1/library/search` with the expected citation metadata.
3. Sign in to the app, review and accept the current privacy notice, then request a topic in the cited-learning screen.
4. Confirm the answer's citations map to the retrieved sources and that a topic with no source remains unanswered.
5. Check `docker compose ... ps` and the API/AI health endpoints before exposing the API to a device.

The Rbuta-to-AI token is short-lived, contains the account ID, a fixed learner tenant, and a gateway-only group, and is signed by the dedicated private key. The AI endpoint rejects other identities. Rbuta independently validates that every returned citation ID and source was present in the evidence it sent.

## Production Boundary

The Compose overlay is a local/staging foundation, not a production security certification. Production deployments should use a secrets manager or orchestrator-managed secret mounts, TLS between services, restricted network policies, encrypted persistent volumes and backups, tested restoration, pinned image digests, dependency scanning, model-license review, and monitored capacity limits. Pre-stage model artifacts and disable container egress if the environment requires inference to remain fully offline. The default local model runs on CPU; benchmark the actual deployment hardware before choosing concurrency or exposing it to users.

This integration uses Rbuta's existing licensed-library retrieval and the AI system's local generator and citation validator. It does not yet synchronize Rbuta library contents into the AI system's separate Chroma/Neo4j hybrid indexes.