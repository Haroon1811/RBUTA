# Build a RAG Pipeline

Retrieval-augmented generation (RAG) gives an LLM relevant passages from your own documents at answer time. This example combines three stores: Chroma for semantic vectors, SQLite for structured document/chunk records and filters, and Neo4j for graph traversal. It does not retrain the LLM, and retrieval can reduce unsupported answers but cannot guarantee correctness.

## 1. Pipeline at a glance

```text
Documents -> parse -> chunks -> +-> embeddings -> Chroma
                                 +-> document/chunk metadata -> SQLite
                                 +-> document/chunk/entity links -> Neo4j

Question -> vector candidates ------------------+
         -> SQLite FTS5 lexical candidates -----+
         -> SQL metadata filters ---------------+-> rank fusion -> prompt -> LLM
         -> graph neighbors/entity relations ---+
```

The code is intentionally split by responsibility:

| File | Responsibility | Main connection |
| --- | --- | --- |
| `loaders.py` | Parse text, Markdown, PDF, HTML, CSV, XLSX, DOCX, and SQLite sources; retain metadata and split into overlapping chunks | Parsing, metadata, and chunking |
| `identifiers.py` | Generate stable document/chunk IDs shared across stores | Cross-database joins |
| `store.py` | Embed chunks, persist them in Chroma, and retrieve vector candidates | Vector indexing and similarity search |
| `metadata_store.py` | Store canonical chunk text, structured metadata, and an FTS5 lexical index in SQLite | Relational filters, exact-term search, and source lookup |
| `graph_store.py` | Store document/chunk links and curated entity relations in Neo4j | Neighbor expansion and graph retrieval |
| `graph_facts.py` | Validate the optional curated graph-facts JSON file | Prevent dangling or unsupported graph edges |
| `hybrid.py` | Incrementally synchronize indexes and fuse vector, lexical, and graph ranks | Hybrid pipeline orchestration |
| `answer.py` | Put retrieved text beside the question, reuse a cached Hugging Face generator, and validate citation IDs | Context augmentation and generation |
| `cli.py` | Connect the steps into `ingest` and `ask` commands | User-facing pipeline |
| `evaluate.py` | Run a fixed question set and record retrieval, answer-proxy, latency, and human-review metrics | Regression evaluation |
| `profiles.py` | Validate industry-specific model, chunking, metadata, graph, ACL, and evaluation settings | Adaptation without changing the core pipeline |
| `security.py` | Carry trusted access groups into every retrieval store | Document-level authorization context |
| `contracts.py` | Define identity, event, and vector/metadata/graph backend protocols | Provider substitution |
| `backends.py` | Adapt Chroma and SQLite to the backend contracts and build tenant-local stores | Local implementation |
| `service.py` | Coordinate tenant-scoped ingestion and answering with injected identity, stores, and telemetry | Hosted application boundary |
| `observability.py` | Allowlist event fields and provide structured logs, OpenTelemetry spans, and low-cardinality metrics | Operations telemetry |
| `health.py` | Probe vector, metadata, and graph providers without returning exception details | Readiness checks |
| `model_runtime.py` | Configure device/thread limits and explicitly warm pinned models | Model lifecycle |
| `parse_worker.py` | Run source adapters in a bounded child process | Untrusted document parsing |
| `model_benchmark.py` | Measure model warm-up, latency distributions, and per-process throughput | Capacity planning |

## Industry profiles and source adapters

Profiles in `profiles/` hold settings that commonly vary by domain: model names, chunking, top-k, required and filterable metadata, graph entity/predicate vocabulary, domain instructions, ACL enforcement, evaluation dataset, and quality gates. The general profile preserves the original behavior. The manufacturing profile is a starter template: adapt its required metadata and evaluation cases to the controlled documents you actually index.

Add industry-specific metadata in a loader or adapter as fields on `TextDocument.metadata`. `required_metadata` makes ingestion fail early when a field is missing. Filterable fields must be scalar values so SQLite and Chroma can apply the same filter. Use `access_groups` to label each document with one or more trusted groups; a document labeled `public` is visible to all groups. In profiles with `enforce_acl: true`, unlabelled documents are not retrievable.

To add a source format, implement a Python adapter that accepts a `Path` and returns `(text, metadata_dict)`, then register it with `register_source_adapter(".erp", load_erp_record)`. Put the adapter module on `PYTHONPATH` and list it in the profile's `adapter_modules` array; the CLI imports those modules before ingestion. For example, a small `company_rag.adapters.erp` module can register an `.erp` loader without editing the core CLI. The shared `TextDocument` and `TextChunk` contracts remain unchanged.

Example commands:

```powershell
python -m rag.cli ingest --profile profiles/manufacturing.json --source data/manufacturing
python -m rag.cli ask --profile profiles/manufacturing.json --question "What isolation step is required for EQ-12?" --access-group maintenance --metadata-filter site=plant-a
python -m rag.cli status --limit 10
python -m rag.cli reconcile --profile profiles/manufacturing.json --source data/manufacturing
python -m rag.evaluate --profile profiles/manufacturing.json --enforce-gates
```

The `--access-group` CLI option is only a local development input, not authentication. A hosted application must construct `AccessContext` from its authenticated identity and enforce the same allowlist on every backend. Never accept access groups supplied directly by an untrusted caller.

## Hosted application integration

`RAGService` is the application-facing facade. It receives a validated profile, a `TenantNamespace`, and a `RAGBackends` bundle. `RAGService.local()` creates per-tenant Chroma and SQLite directories and a tenant-specific Neo4j workspace. For managed stores, implement the protocols in `contracts.py` and pass those providers in `RAGBackends`; hybrid ranking and answer generation do not need to know which vendor implements them.

`rag.api` supplies a FastAPI application boundary and `JWTIdentityProvider`. The bearer middleware verifies RS256 signatures against the configured HTTPS JWKS endpoint and validates issuer, audience, required expiry, subject, and tenant claims before routing. `tid` and `groups` are the default tenant and group claim names; override them only to match the trusted identity provider's documented token contract. The request body accepts no identity, tenant, or group fields. The verified tenant claim selects a tenant service, and `RAGService.answer_request()` builds the `AccessContext` from the middleware-attached principal. Never derive authorization groups from query parameters, headers other than the verified bearer token, or JSON input.

Configure `JWT_JWKS_URL`, `JWT_ISSUER`, and `JWT_AUDIENCE` in `.env` or the process environment. Optional settings are `JWT_TENANT_CLAIM`, `JWT_GROUPS_CLAIM`, `JWT_LEEWAY_SECONDS` (0-60), `RAG_PROFILE`, and `RAG_DATA_DIR`. The built-in service registry uses local tenant storage; inject a managed service resolver with `create_app(identity_provider, service_resolver, profile=profile)` for hosted stores so startup warms that deployment's configured models. Launch locally with:

```powershell
uvicorn rag.api:create_app --factory --host 127.0.0.1 --port 8000
```

The public `GET /health/live` and `GET /health/ready` endpoints are unauthenticated. Startup warms the profile's pinned embedding and generation models before readiness becomes `ready`; a warm-up failure leaves liveness healthy, reports readiness as `503`, and causes queries to return retryable `503` until the process is restarted successfully. Readiness reports process-wide model status. Since vector and relational stores are tenant-scoped, their health is checked for the authenticated tenant during each query rather than represented by one global readiness result. `POST /v1/query` requires a bearer token and accepts `question`, optional `metadata_filters`, and optional `top_k`. The default launch binds to localhost; production deployments must terminate TLS at a trusted ingress, restrict network exposure, and configure their identity provider and storage backends. Applications can also inject an `EventSink`; `LoggingEventSink` is the built-in structured-logging option, and an adapter can forward events to OpenTelemetry or a metrics platform. Events intentionally omit question, answer, prompt, and document text.

The API enforces a 16 KiB request-body limit, `top_k` up to 20, at most four in-flight queries, a 60-second query deadline, and 60 requests per authenticated subject and tenant per 60 seconds by default. Override these with `RAG_API_MAX_REQUEST_BYTES`, `RAG_API_MAX_TOP_K`, `RAG_API_MAX_CONCURRENT_QUERIES`, `RAG_API_QUERY_TIMEOUT_SECONDS`, `RAG_API_RATE_LIMIT_REQUESTS`, and `RAG_API_RATE_LIMIT_WINDOW_SECONDS`. Oversized bodies return non-retryable `413`; invalid or excessive `top_k` returns non-retryable `422`; rate limiting returns retryable `429` with `Retry-After`; full query capacity or unavailable models/backends returns retryable `503`; and a deadline returns retryable `504`. A timed-out request never receives a partial answer. Unexpected failures return a generic non-retryable `500` without internal details.

Rate-limit state and the in-flight query gate are process-local, so multi-worker or multi-host deployments must enforce equivalent shared limits at the gateway or with shared infrastructure. Cancellation is cooperative: it is checked between retrieval stages, while waiting for model semaphores, and during supported Transformers generation. A backend or model call that cannot be interrupted may continue after the client receives `504`; its capacity remains occupied until that work actually exits, preventing timeouts from creating unbounded background work.

The regular CLI remains a backward-compatible, single-tenant local workflow. Use `RAGService` behind an application boundary for tenant-scoped deployments; do not expose CLI-supplied access groups as a production authorization mechanism.

### Recoverable ingestion and version promotion

`build_hybrid_index()` records a durable job and independent vector, graph, relational, and promotion checkpoints in SQLite. It fingerprints the input snapshot and settings; absent an explicit key, the fingerprint is the idempotency key. Reusing an explicit key with different input is rejected. Each store is retried up to three times by default with bounded exponential backoff; configure `max_attempts` from 1 to 5. Completed stores are not repeated when a worker restarts and reclaims an expired one-hour lease. Backends must treat source replacement as idempotent because a process can stop after a write but before recording its checkpoint. The job ledger persists progress, not the parsed document payload: a retry must reload or resubmit the same source snapshot and use the same idempotency key.

CLI ingestion accepts `--idempotency-key` and `--max-attempts`. Inspect per-store states, attempt counts, and sanitized error types with:

```powershell
python -m rag.cli status --jobs --limit 20
python -m rag.cli ingest --source data/knowledge_base --idempotency-key nightly-2026-11-26
```

An exhausted job or store is marked `quarantined`; exception messages and document content are not persisted in job progress. Repair the underlying failure and use a new key to start a fresh reconciliation. File-level parser failures remain separately quarantined and are retained in ingestion history. The default ledger is the configured metadata SQLite database; keep it on durable storage. `RAGService` accepts an injected SQLite `job_store` and exposes `ingestion_jobs()` for polling. SQLite on ephemeral disks or shared network filesystems is not a multi-host job queue; clustered deployments need a durable queue/ledger with equivalent atomic claims and checkpoint semantics.

For blue-green availability, pass a `staging_backends` bundle, a unique `version_id`, and a `promote_version(version_id)` callback to `RAGService.ingest()` or `build_hybrid_index()`. The staging bundle must point to a new vector collection, relational database, and graph workspace; the coordinator forces a full build, rejects partial/quarantined input, verifies the three resulting counts, then retries and records promotion. The callback must atomically switch the host's active-version pointer and be safe to repeat after a worker crash. The service switches its own backend bundle only after that callback succeeds. Keep the prior version available for in-flight readers and rollbacks; retire it only after the deployment's reader-drain and retention policy permits. This library supplies the coordination hook, not a storage-vendor-specific version catalog or pointer implementation.

## Tenant lifecycle and data protection

### Onboarding and deletion

Onboard a tenant only after its canonical tenant ID is registered with the trusted identity provider and the host's tenant registry. The verified tenant claim selects `TenantNamespace.create(tenant_id, configured_data_root)`; never create a tenant from a request-body value. Map groups from the verified identity provider to document `access_groups`, provision the service with `RAGService.local()` or managed backends, and run a test ingest plus retrieval check before enabling traffic. Namespace directories and the Neo4j workspace are created as data is first indexed.

For deletion, first disable the tenant in the identity/service registry, revoke or expire credentials, stop its workers, and ensure no ingestion is in flight. Then delete the exact tenant namespace and graph workspace. `delete_tenant_data()` checks the confirmation ID and derived paths, verifies the graph workspace matches, deletes that workspace, and removes only the tenant's hashed local data directory (including its Chroma files, SQLite database, and SQLite sidecars):

```python
from rag.graph_store import Neo4jGraphStore
from rag.security import TenantNamespace
from rag.tenant_lifecycle import delete_tenant_data

namespace = TenantNamespace.create(tenant_id, configured_data_root)
graph = Neo4jGraphStore(workspace_id=namespace.graph_workspace_id)
try:
    delete_tenant_data(namespace, graph, confirm_tenant_id=tenant_id)
finally:
    graph.close()
```

Stop and close the tenant service before running this operation. It is safe to retry after a partial failure, but graph and filesystem deletion are not one distributed transaction; record the deletion as pending until both complete. Remove the tenant's registry entry only after confirming deletion. Deletion does not erase copies already present in backups; keep a deletion tombstone outside the restored data and reapply it after any restore until all backups containing that tenant expire.

If the service uses a job ledger stored outside the tenant directory, pass that same ledger as `job_store=...` to `delete_tenant_data()`. It deletes only records carrying this tenant's namespace scope; other tenants' jobs remain intact.

Tenant namespaces are routing identifiers, not encryption and not a hard security boundary. A shared process, OS account, Chroma host, SQLite filesystem, or Neo4j database administrator can access multiple tenants. The graph `workspace_id` is an application-level query constraint, not a Neo4j authorization boundary. For mutually untrusted tenants, use separate service identities and isolated storage/database instances or equivalent vendor-enforced access controls; do not rely on namespace hashing alone.

### Retention and encryption

Use this baseline unless the data owner or law requires a shorter period: indexed source content and derived chunks remain only while the source is authorized; removing a source must be followed by a successful reconciliation. Retain ingestion run and quarantine-error records for 90 days, security/operational logs for 30 days, and encrypted backups for 35 days. A legal hold may extend retention; a deletion request does not override a hold. The library does not schedule these expirations, so the host must implement and monitor database, log-platform, and backup lifecycle jobs. Keep the deletion tombstone until every backup containing the tenant has expired.

The local Chroma, SQLite, and graph stores do not provide application-managed at-rest encryption. Encrypt their host volumes using the platform's managed disk encryption, protect keys with a KMS or equivalent, and restrict storage and backup access to the service identity. Encrypt backups separately and keep recovery keys outside the backup set. Require HTTPS between clients and the API, use TLS for remote Neo4j (`neo4j+s://` or `bolt+s://`), and protect credentials in a secrets manager. Local loopback development endpoints are not a production transport configuration.

### Backup and restore

Because vector, relational, and graph writes do not share a transaction, take a consistent recovery point: stop tenant writers, complete and verify reconciliation, snapshot the tenant's entire local namespace directory, and take a Neo4j database backup in the same quiesced window. A shared Neo4j database backup contains multiple workspaces; protect it as multi-tenant data and do not treat it as a tenant-only export. Record the backup timestamp, namespace/tenant registry version, encryption-key reference, and deletion-tombstone watermark with the backup catalog.

For restore, keep traffic stopped; restore the matching local namespace snapshot and Neo4j database backup, reapply deletion tombstones newer than that backup, and verify tenant workspace IDs and per-store document/chunk counts. Run the host's tenant-specific reconciliation and retrieval smoke tests before restoring traffic. If only one store is restored, keep the tenant offline until reconciliation repairs and validates all three stores. Test this procedure periodically in an isolated recovery environment; never validate by restoring over production data.

## 2. Install and prepare documents

From the project root, install the packages in `requirements.txt` and configure local Neo4j:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set a local Neo4j password. The `.env` file is ignored by Git. Start the graph database with Docker Compose:

```powershell
docker compose up -d
```

Put supported files in `data/knowledge_base/`: `.txt`, `.md`, text-based `.pdf`, `.html`/`.htm`, `.csv`, `.xlsx`, `.docx`, or read-only SQLite `.db`/`.sqlite`/`.sqlite3` files. Scanned PDFs need OCR before text can be extracted. SQLite ingestion reads user tables only, limits each table to 5,000 rows, and truncates each cell value to 1,000 characters. For other SQL servers, export selected records to a supported format or add a source adapter. The first run downloads the embedding and generation models. Each selected model is then cached in-process and reused; model calls are serialized within the process.

Neo4j uses ports `7474` (browser) and `7687` (Bolt). To stop it, run `docker compose down`; the named volume keeps graph data between restarts.

## 3. Ingest: parse, chunk, embed, index

```powershell
python -m rag.cli ingest
```

`cli.py` calls `load_documents()` in `loaders.py`, which extracts text, a relative source path, and format-derived metadata such as title, author, type, and modified time. HTML scripts/styles are excluded; spreadsheet and CSV rows are converted to labeled text. `make_chunks()` copies document metadata onto each chunk and uses recursive separator-aware splitting: paragraph breaks first, then lines, sentence endings, spaces, and a hard character split if needed. Pieces are merged up to the 900-character target with 150 characters of overlap. These sizes count characters, not model tokens.

`store.py` uses `sentence-transformers/all-MiniLM-L6-v2` to turn each chunk into a vector and stores vectors, shared IDs, and serializable metadata in Chroma at `data/chroma_db/`. `metadata_store.py` stores canonical chunk text, content hashes, structured source metadata, and a synchronized FTS5 index in `data/knowledge.sqlite3`. Neo4j stores document/chunk metadata, `Document -> HAS_CHUNK -> Chunk`, neighboring-chunk links, and explicit entity relationships from `data/knowledge_base/graph_facts.json`.

Graph facts are curated JSON, not automatically guessed from prose. Each relationship names its source document, and ingestion rejects unknown documents or undeclared entities. Add entities and relationships to that file using the existing sample as a template. This keeps graph edges explainable and grounded in a source.

Ingestion compares document and chunk hashes against the SQLite catalog. New or edited files and files whose chunk boundaries changed are re-embedded; removed files are deleted. Metadata-only changes update SQLite, Chroma metadata, Neo4j properties, and normalized ACL rows without re-embedding. Neo4j also checks for missing or inconsistent chunks and repairs them. Curated graph facts are refreshed each run. Invalid files are quarantined individually while other documents continue; incremental ingestion retains the last indexed version of a quarantined source. The run is marked `partial` and `status` reports each rejected source and error. A full rebuild refuses to proceed while any file is quarantined, avoiding loss of last-known-good indexed content. Use `--full-rebuild` after changing the embedding model; `reconcile` explicitly rebuilds all stores. Durable per-store checkpoints, idempotency, and bounded retries improve recovery, but ordinary in-place ingestion can still expose a temporary cross-store mismatch; use staged versions and promotion when readers must remain on the last fully consistent index.

```powershell
python -m rag.cli ingest --source data/knowledge_base --chunk-size 1200 --chunk-overlap 180
python -m rag.cli ingest --full-rebuild
```

XLSX and DOCX parsing use `openpyxl` and `python-docx`, installed through `requirements.txt`.

## 4. Ask: retrieve, augment, generate

```powershell
python -m rag.cli ask --question "What does our onboarding guide say about account access?"
```

`hybrid.py` retrieves vector and SQLite FTS5 lexical candidates, asks Neo4j for adjacent chunks and source-backed entity matches, then loads canonical text and metadata from SQLite. It combines vector, lexical, and graph ranks using reciprocal-rank fusion, rather than adding incomparable raw scores. `generate_answer()` labels passages and graph triples as evidence, includes SQLite document type and modified date, assigns source IDs such as `[S1]`, and asks the model to cite factual claims. Citation IDs are checked against the evidence supplied to the model; an answer with missing or fabricated citation IDs is replaced with a verification failure message. This check validates citation membership, not whether the cited text semantically entails every claim. If evidence is absent, the requested response is `I could not find this in the provided evidence.` The CLI prints the source-ID mapping after the answer.

SQLite-backed filters can narrow retrieval by file type or a source-path substring:

```powershell
python -m rag.cli ask --question "How does RAG use embeddings?" --file-type md
python -m rag.cli ask --question "What is described in the getting-started note?" --source-contains getting-started
```

Keep the embedding model the same between indexing and querying. If you change it, re-run ingestion so stored vectors and query vectors share the same space. To use a different local generation model, pass `--generation-model`; choose a model compatible with the Transformers `text2text-generation` task or adapt the pipeline task in `answer.py`.

## 5. Evaluate changes

The dataset comes from the active profile unless `--dataset` overrides it. Run the evaluation after ingestion:

```powershell
python -m rag.evaluate
python -m rag.evaluate --interactive-review
python -m rag.evaluate --profile profiles/manufacturing.json --enforce-gates
```

The JSON report is written to `data/evaluation/results/latest.json` (ignored by Git). It records per-case retrieval/generation latency, source-level precision and recall for vector, lexical, and graph candidates, expected-answer-term coverage as a rough correctness proxy, citation validation, and whether an unanswerable case received the exact requested abstention. Profile gates can require minimum mean source recall, citation-validation rate, and abstention accuracy; `--enforce-gates` exits nonzero when a configured gate fails. Cases may include `access_groups` and `metadata_filters`, so an industry suite can test authorization behavior. `--interactive-review` additionally asks a human to score correctness and faithfulness from 1 to 5. Those qualities need evidence-aware review; term overlap and citation membership alone do not prove correctness or faithfulness.

For retrieval quality, source precision measures how many retrieved source files are expected, while source recall measures how many expected source files were found. Review the saved answer alongside its evidence sources; graph facts and passages should support each cited claim. Keep the question set and model settings fixed when comparing changes. Track:

- **Retrieval precision/recall:** Are the expected source files present, and are irrelevant sources being added?
- **Faithfulness and answer correctness:** Do the answer and citations agree with the passages and graph facts?
- **Latency:** Compare retrieval, generation, and total latency per case.
- **Abstention:** Does the system refuse to guess when the evidence is missing?

For larger suites, RAGAS can add context precision/recall, faithfulness, and answer relevancy metrics; review those scores against human judgments before using them as release gates.

## 6. Improve one bottleneck at a time

1. **Chunking:** This example uses recursive splitting. If retrieved passages still omit needed details, adjust size/overlap or evaluate semantic chunking, which uses embeddings to group related sentences. Agentic chunking is a more experimental option for cases where simpler methods fail.
2. **Metadata:** Preserve fields such as date, author, document type, and trust level in Chroma metadata; filter by them when the query needs a specific scope.
3. **Hybrid retrieval:** SQLite FTS5 keyword search is now fused with vectors and graph ranks for exact names, IDs, and rare terms. Evaluate domain-specific tokenization and reranking separately.
4. **Reranking:** Retrieve a broader set first, then use a cross-encoder or hosted reranker to sort query-passage pairs more precisely.
5. **Query/context handling:** Rewrite unclear queries, cap context to the model's token budget, or distill long retrieved material for the specific question.
6. **Model tuning:** Fine-tune embeddings only when evaluation shows domain-specific retrieval failures. Fine-tune the generator for response behavior or format; it does not replace retrieval of changing facts.
7. **Architecture and safeguards:** Extend profiles and adapters before changing core retrieval. Add identity-provider integration for trusted ACL groups, validate all metadata sources, protect sensitive documents, and check outputs before deployment.

## Production deployment boundary

This remains a reference pipeline, not a production service. `RAGService`, backend protocols, tenant namespaces, and event sinks provide integration points, but the application must still supply a trusted identity provider and deploy behind an authenticated service boundary. The CLI's `--access-group` value is caller-asserted and must never be treated as identity in a hosted deployment. Production deployments still need secrets management, encryption and backup/restore procedures, alerting and SLOs for emitted events, health checks, dependency/model pinning, gateway-level shared rate and capacity controls where applicable, and a recovery plan for partial cross-store ingestion failures. Validate custom backend implementations against the protocols and run end-to-end tests against the actual services/models used in deployment. The citation check only rejects missing or unknown source IDs; it cannot establish that a claim is supported by its cited passage.

This example deliberately keeps the retrieve-then-generate core small. Reranking, agent memory, and industry-specific identity integration remain optional extensions; vector/lexical/graph retrieval and configurable profiles are already implemented.

## Operational controls

### Telemetry and readiness

`RAGService` uses `OpenTelemetryEventSink` by default. It records only registered event names and per-event allowlisted fields; values are type-checked and bounded. Logs and spans exclude question, answer, prompt, document text, source paths, exception messages, tokens, and passwords. Error events retain the exception class only. The metrics use event names as their only dimension, avoiding tenant IDs and request IDs as high-cardinality metric labels.

The host should configure OpenTelemetry SDK providers and OTLP exporters before constructing the service. `RAGService.readiness()` returns only dependency status labels. It remains `not_ready` until `RAGService.warm()` successfully loads and exercises both configured models. The API exposes a public liveness probe; deployment-specific hosts should add a readiness endpoint backed by `RAGService.readiness()` and configure alert thresholds for exported metrics.

```python
from rag.observability import OpenTelemetryEventSink
from rag.profiles import load_profile
from rag.service import RAGService

service = RAGService.local(
    load_profile("profiles/manufacturing.json"),
    tenant_id="plant-a",
    event_sink=OpenTelemetryEventSink(),
)
service.warm()
if service.readiness()["status"] != "ready":
    raise RuntimeError("RAG dependencies or models are not ready")
```

Close the service during worker shutdown. `warm()` downloads missing model files from Hugging Face by immutable commit revision; subsequent inference uses the local model files. The current generator and embedder run locally and do not send prompts or documents to a hosted model API. If a hosted model adapter is introduced, require security/privacy approval, regional processing guarantees, no-training/no-retention terms, and an explicit data classification check before routing any evidence to it.

### Ingestion safety

`load_documents()` defaults to 1,000 supported files, 25 MiB per file, 250 MiB total, 10,000 OOXML archive entries, 100 MiB expanded OOXML content, a 100:1 compression ratio, 5 million extracted characters, and 45 seconds per parser process. Values can be changed with `RAG_MAX_FILES`, `RAG_MAX_FILE_BYTES`, `RAG_MAX_TOTAL_BYTES`, `RAG_MAX_ARCHIVE_ENTRIES`, `RAG_MAX_ARCHIVE_BYTES`, `RAG_MAX_ARCHIVE_RATIO`, `RAG_MAX_EXTRACTED_CHARACTERS`, and `RAG_PARSER_TIMEOUT_SECONDS`.

Each parser runs in a child process with a timeout. Its temporary directory is private to the current OS user and removed when parsing completes or times out; parser output stays in process pipes rather than being written as temporary document text. Secret-like environment variables are not passed to the parser worker. This is process isolation, **not** a complete sandbox: deployments accepting hostile uploads should additionally run workers as an unprivileged account or in a restricted container/AppContainer with no network and read-only access to the staged input.

Malware scanning is injectable. For ClamAV, set `RAG_CLAMSCAN_PATH` to the scanner executable. Set `RAG_REQUIRE_MALWARE_SCAN=1` in a hosted ingestion environment so startup fails rather than silently accepting files without a configured scanner. Scanner timeouts are controlled by `RAG_SCANNER_TIMEOUT_SECONDS`. Without that required flag, local development may run without a scanner.

Stage uploads in a dedicated directory with restrictive permissions; do not let callers choose arbitrary server paths. No PII/DLP classifier is bundled, so classify and redact sensitive content before indexing where policy requires it. Chroma stores chunk text as well as vectors, SQLite stores canonical chunk text, and Neo4j stores graph metadata. Encrypt their volumes/backups at rest and restrict operator access. To delete a source from the indexes, remove it from the source set and run `python -m rag.cli reconcile --source <source-directory>`; expire or erase matching backups separately. Ingestion history and exported telemetry have no automatic retention policy: configure retention and deletion in the host database/logging platform and document the organization’s retention period before deployment.

### Model limits and benchmark

Both checked-in profiles pin `all-MiniLM-L6-v2` and `Qwen/Qwen3-0.6B` to immutable Hugging Face commit SHAs. The Qwen generator is Apache-2.0 licensed and runs through the causal `text-generation` pipeline with its tokenizer chat template. Its BF16 weights are about 1.5 GB; allow additional memory for runtime and inference, and benchmark on target hardware. Chroma records the embedding revision and refuses retrieval against a mismatched model/revision; reindex with `reconcile` after changing the embedding model, but a generator-only change does not require reindexing. The direct Python dependencies in `requirements.txt` are exact-pinned. They are not a complete transitive, hash-locked environment; produce and review a platform-specific hashed lock file from the tested CI environment before a regulated or reproducible release.

Set `RAG_MODEL_DEVICE` to `cpu`, `cuda`, or `cuda:N`; `RAG_TORCH_NUM_THREADS` bounds PyTorch CPU threads. `RAG_EMBEDDING_BATCH_SIZE` and `RAG_EMBEDDING_CONCURRENCY` bound embedding memory and work; `RAG_MAX_QUESTION_CHARACTERS` and `RAG_MAX_INPUT_TOKENS` cap request/context size; `RAG_GENERATION_CONCURRENCY` and `RAG_MAX_NEW_TOKENS` bound generation work/output. Defaults favor a single worker and modest memory use. These are per-process limits, not host-wide memory quotas; enforce RAM/VRAM limits with the process manager or container runtime and budget for one model copy per worker process.

Benchmark the actual deployment hardware and model cache before choosing worker counts:

```powershell
python -m rag.model_benchmark --profile profiles/manufacturing.json --iterations 20 --output data/evaluation/results/model-benchmark.json
```

The benchmark uses synthetic input and reports warm-up, mean/p50/p95 latency, and per-process request throughput for embedding and generation. It does not include retrieval, network, concurrency contention, or end-to-end API overhead; use `rag.evaluate` and deployment load tests for those.

### Tests and CI

Run the unit/security suite with:

```powershell
python -m unittest discover -s tests -v
```

Live contracts are opt-in locally with `RAG_RUN_LIVE_CONTRACT_TESTS=1`; they exercise real Chroma persistence using the pinned embedding model and Neo4j workspace scoping, including two-tenant reconciliation, deletion, and failure isolation for identical source/chunk IDs. SQLite tenant separation and guarded deletion are covered by the regular unit suite. The GitHub Actions workflow starts disposable Neo4j and runs the live contracts. The prompt-injection test verifies evidence delimiting and citation-ID rejection, not semantic robustness; production evaluation still needs domain-specific adversarial cases and human review.