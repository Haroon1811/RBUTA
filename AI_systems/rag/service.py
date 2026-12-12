from pathlib import Path
from time import perf_counter
from typing import Any, Callable

from rag.backends import create_local_backends
from rag.contracts import EventSink, IdentityProvider, RAGBackends
from rag.hybrid import build_hybrid_index, retrieve_hybrid
from rag.loaders import TextChunk, TextDocument
from rag.metadata_store import SQLiteMetadataStore
from rag.profiles import RAGProfile
from rag.security import AccessContext, TenantNamespace, validate_document_access
from rag.store import DEFAULT_EMBEDDING_MODEL
from rag.answer import generate_answer
from rag.health import readiness_report
from rag.observability import OpenTelemetryEventSink, emit_safely, operation_span
from rag.model_runtime import check_cancelled, validate_question, warm_models


class RAGService:
    def __init__(
        self,
        profile: RAGProfile,
        namespace: TenantNamespace,
        backends: RAGBackends,
        event_sink: EventSink | None = None,
        job_store: SQLiteMetadataStore | None = None,
    ):
        self.profile = profile
        self.namespace = namespace
        self.backends = backends
        self.event_sink = event_sink or OpenTelemetryEventSink()
        self.job_store = job_store
        self._models_warmed = False

    @classmethod
    def local(
        cls,
        profile: RAGProfile,
        tenant_id: str = "default",
        data_dir: Path | None = None,
        event_sink: EventSink | None = None,
        job_store: SQLiteMetadataStore | None = None,
    ) -> "RAGService":
        namespace = (
            TenantNamespace.create(tenant_id)
            if data_dir is None
            else TenantNamespace.create(tenant_id, data_dir)
        )
        backends = create_local_backends(
            namespace,
            profile.embedding_model,
            profile.embedding_revision,
        )
        return cls(profile, namespace, backends, event_sink, job_store)

    def answer(
        self,
        question: str,
        access_context: AccessContext,
        metadata_filters: dict[str, object] | None = None,
        top_k: int | None = None,
        cancellation_event: Any | None = None,
    ) -> tuple[str, list[dict[str, str]]]:
        try:
            check_cancelled(cancellation_event)
            validate_question(question)
            self._validate_context(access_context)
            self._validate_filters(metadata_filters)
        except (PermissionError, ValueError) as error:
            emit_safely(self.event_sink, "rag.request.rejected", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
                "error_type": type(error).__name__,
            })
            raise
        emit_safely(self.event_sink, "rag.authorization.allowed", {
            "tenant_key": self.namespace.key,
            "request_id": access_context.request_id,
            "decision": "allow",
        })
        started = perf_counter()
        try:
            with operation_span(self.event_sink, "rag.retrieval", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
            }):
                matches, graph_facts = retrieve_hybrid(
                    question,
                    self.backends.graph,
                    vector_db_path=self.namespace.vector_path,
                    metadata_db_path=self.namespace.metadata_path,
                    embedding_model=self.profile.embedding_model,
                    embedding_revision=self.profile.embedding_revision,
                    top_k=top_k if top_k is not None else self.profile.top_k,
                    access_context=access_context,
                    metadata_filters=metadata_filters,
                    vector_backend=self.backends.vector,
                    metadata_backend=self.backends.metadata,
                    cancellation_event=cancellation_event,
                )
            check_cancelled(cancellation_event)
            retrieval_ms = (perf_counter() - started) * 1000
            emit_safely(self.event_sink, "rag.retrieval.completed", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
                "retrieval_latency_ms": retrieval_ms,
                "passage_count": len(matches),
                "graph_fact_count": len(graph_facts),
            })
            with operation_span(self.event_sink, "rag.generation", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
            }):
                answer, citations = generate_answer(
                    question,
                    matches,
                    self.profile.generation_model,
                    graph_facts,
                    self.profile.domain_instruction,
                    model_revision=self.profile.generation_revision,
                    max_new_tokens=self.profile.generation_max_new_tokens,
                    cancellation_event=cancellation_event,
                )
            emit_safely(self.event_sink, "rag.answer.completed", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
                "total_latency_ms": (perf_counter() - started) * 1000,
                "citation_count": len(citations),
            })
            return answer, citations
        except Exception as error:
            emit_safely(self.event_sink, "rag.request.failed", {
                "tenant_key": self.namespace.key,
                "request_id": access_context.request_id,
                "error_type": type(error).__name__,
            })
            raise

    def answer_request(
        self,
        question: str,
        request: Any,
        identity_provider: IdentityProvider,
        metadata_filters: dict[str, object] | None = None,
        top_k: int | None = None,
        cancellation_event: Any | None = None,
    ) -> tuple[str, list[dict[str, str]]]:
        try:
            principal = identity_provider.resolve(request)
        except Exception as error:
            emit_safely(self.event_sink, "rag.identity.failed", {
                "tenant_key": self.namespace.key,
                "error_type": type(error).__name__,
            })
            raise
        context = AccessContext.from_principal(principal)
        check_cancelled(cancellation_event)
        return self.answer(question, context, metadata_filters, top_k, cancellation_event)

    def ingest(
        self,
        source_dir: Path,
        documents: list[TextDocument],
        chunks: list[TextChunk],
        graph_facts_path: Path | None = None,
        full_rebuild: bool = False,
        errors: list[dict[str, str]] | None = None,
        preserve_sources: set[str] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
        retry_backoff_seconds: float = 0.25,
        staging_backends: RAGBackends | None = None,
        version_id: str | None = None,
        promote_version: Callable[[str], None] | None = None,
    ) -> dict[str, int | str]:
        try:
            if self.profile.enforce_acl:
                validate_document_access(documents)
            result = build_hybrid_index(
                source_dir,
                documents,
                chunks,
                self.backends.graph,
                vector_db_path=self.namespace.vector_path,
                metadata_db_path=self.namespace.metadata_path,
                embedding_model=self.profile.embedding_model or DEFAULT_EMBEDDING_MODEL,
                embedding_revision=self.profile.embedding_revision,
                graph_facts_path=graph_facts_path or self.profile.graph_facts,
                full_rebuild=full_rebuild,
                profile_name=self.profile.name,
                allowed_entity_types=self.profile.allowed_entity_types,
                allowed_predicates=self.profile.allowed_predicates,
                ingestion_errors=errors,
                preserve_sources=preserve_sources,
                vector_backend=self.backends.vector,
                metadata_backend=self.backends.metadata,
                idempotency_key=idempotency_key,
                max_attempts=max_attempts,
                retry_backoff_seconds=retry_backoff_seconds,
                staging_backends=staging_backends,
                version_id=version_id,
                promote_version=promote_version,
                job_store=self.job_store,
                idempotency_scope=self.namespace.key,
            )
        except Exception as error:
            emit_safely(self.event_sink, "rag.ingestion.failed", {
                "tenant_key": self.namespace.key,
                "error_type": type(error).__name__,
            })
            raise
        if staging_backends is not None:
            self.backends = staging_backends
        emit_safely(self.event_sink, "rag.ingestion.completed", {
            "tenant_key": self.namespace.key,
            "run_id": result.get("ingestion_run_id"),
            "job_id": result.get("ingestion_job_id"),
            "document_count": result.get("documents"),
            "chunk_count": result.get("vector"),
            "quarantined_count": result.get("quarantined_documents", 0),
        })
        return result

    def ingestion_jobs(self, limit: int = 20) -> list[dict[str, object]]:
        job_store = self.job_store or SQLiteMetadataStore(self.namespace.metadata_path)
        return job_store.list_ingestion_jobs(limit, self.namespace.key)

    def readiness(self) -> dict[str, Any]:
        return readiness_report(self.backends, models_ready=self._models_warmed)

    def warm(self) -> dict[str, float]:
        try:
            with operation_span(self.event_sink, "rag.model_warmup", {
                "tenant_key": self.namespace.key,
            }):
                timings = warm_models(self.profile)
        except Exception as error:
            self._models_warmed = False
            emit_safely(self.event_sink, "rag.models.warm_failed", {
                "tenant_key": self.namespace.key,
                "error_type": type(error).__name__,
            })
            raise
        self._models_warmed = True
        emit_safely(self.event_sink, "rag.models.warmed", {
            "tenant_key": self.namespace.key,
            **timings,
        })
        return timings

    def close(self) -> None:
        closed = set()
        for backend in (self.backends.vector, self.backends.metadata, self.backends.graph):
            close = getattr(backend, "close", None)
            if callable(close) and id(backend) not in closed:
                close()
                closed.add(id(backend))

    def _validate_context(self, access_context: AccessContext) -> None:
        if access_context.tenant_id.casefold() != self.namespace.tenant_id:
            raise PermissionError("Request tenant does not match this RAG service namespace")
        if self.profile.enforce_acl and not access_context.enforce:
            raise PermissionError("The active profile requires enforced access checks")

    def _validate_filters(self, metadata_filters: dict[str, object] | None) -> None:
        unsupported = set(metadata_filters or {}) - set(
            self.profile.filterable_metadata_fields
        )
        if unsupported:
            raise ValueError(
                "Metadata filters are not enabled by the active profile: "
                + ", ".join(sorted(unsupported))
            )