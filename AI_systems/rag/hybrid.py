import hashlib
import json
from pathlib import Path
import time
from typing import Any, Callable
from uuid import uuid4

from rag.contracts import MetadataBackend, RAGBackends, VectorBackend
from rag.graph_store import DEFAULT_GRAPH_FACTS_PATH, Neo4jGraphStore
from rag.identifiers import content_hash, metadata_hash
from rag.loaders import TextChunk, TextDocument
from rag.metadata_store import DEFAULT_METADATA_PATH, SQLiteMetadataStore
from rag.model_runtime import check_cancelled, validate_question
from rag.profiles import DEFAULT_EMBEDDING_REVISION
from rag.security import AccessContext
from rag.store import (
    COLLECTION_NAME,
    DEFAULT_DB_PATH,
    DEFAULT_EMBEDDING_MODEL,
    build_index,
    retrieve,
    sync_index as sync_vector_index,
)


def _build_hybrid_index_impl(
    source_dir: Path,
    documents: list[TextDocument],
    chunks: list[TextChunk],
    graph_store: Neo4jGraphStore,
    vector_db_path: Path = DEFAULT_DB_PATH,
    metadata_db_path: Path = DEFAULT_METADATA_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    graph_facts_path: Path = DEFAULT_GRAPH_FACTS_PATH,
    full_rebuild: bool = False,
    allowed_entity_types: tuple[str, ...] = (),
    allowed_predicates: tuple[str, ...] = (),
    preserve_sources: set[str] | None = None,
    vector_backend: VectorBackend | None = None,
    metadata_backend: MetadataBackend | None = None,
    embedding_revision: str = DEFAULT_EMBEDDING_REVISION,
    *,
    job_store: SQLiteMetadataStore,
    job_id: str,
    lease_owner: str,
    max_attempts: int,
    retry_backoff_seconds: float,
    lease_seconds: int,
) -> dict[str, int]:
    metadata_store = metadata_backend or SQLiteMetadataStore(metadata_db_path)
    previous_state = metadata_store.get_index_state()
    current_sources = {document.source for document in documents}
    chunks_by_source: dict[str, list[TextChunk]] = {}
    for chunk in chunks:
        chunks_by_source.setdefault(chunk.source, []).append(chunk)

    changed_sources = set()
    metadata_changed_sources = set()
    for document in documents:
        prior = previous_state.get(document.source)
        current_chunk_hashes = tuple(
            (chunk.chunk_index, content_hash(chunk.text))
            for chunk in chunks_by_source.get(document.source, [])
        )
        content_changed = (
            prior is None
            or prior["content_hash"] != content_hash(document.text)
            or prior["chunk_hashes"] != current_chunk_hashes
        )
        if content_changed:
            changed_sources.add(document.source)
        elif prior["metadata_hash"] != metadata_hash(document.metadata):
            metadata_changed_sources.add(document.source)

    preserve_sources = preserve_sources or set()
    removed_sources = set(previous_state) - current_sources - preserve_sources
    if full_rebuild:
        changed_sources = current_sources
        metadata_changed_sources = set()
        vector_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "vector",
            lambda: (
                vector_backend.build_index(chunks)
                if vector_backend
                else build_index(
                    chunks,
                    vector_db_path,
                    embedding_model,
                    model_revision=embedding_revision,
                )
            ),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
        graph_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "graph",
            lambda: graph_store.rebuild_index(
                documents,
                chunks,
                graph_facts_path,
                allowed_entity_types,
                allowed_predicates,
            ),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
        metadata_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "relational",
            lambda: metadata_store.replace_index(source_dir, documents, chunks),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
    else:
        vector_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "vector",
            lambda: (
                vector_backend.sync_index(
                    chunks,
                    changed_sources,
                    removed_sources,
                    metadata_changed_sources,
                )
                if vector_backend
                else sync_vector_index(
                    chunks,
                    changed_sources,
                    removed_sources,
                    vector_db_path,
                    embedding_model,
                    metadata_changed_sources,
                    model_revision=embedding_revision,
                )
            ),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
        graph_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "graph",
            lambda: graph_store.sync_index(
                documents,
                chunks,
                changed_sources,
                removed_sources,
                graph_facts_path,
                metadata_changed_sources,
                allowed_entity_types,
                allowed_predicates,
                preserve_sources,
            ),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
        metadata_count = _run_store_step(
            job_store,
            job_id,
            lease_owner,
            "relational",
            lambda: metadata_store.sync_index(
                source_dir,
                documents,
                chunks,
                changed_sources,
                removed_sources,
            ),
            max_attempts,
            retry_backoff_seconds,
            lease_seconds,
        )
    preserved_chunk_count = sum(
        len(previous_state[source]["chunk_hashes"])
        for source in preserve_sources & set(previous_state)
    )
    expected_count = len(chunks) + preserved_chunk_count
    if {vector_count, graph_count, metadata_count} != {expected_count}:
        raise RuntimeError(
            "The vector, graph, and relational indexes contain different chunk counts. "
            "Rerun ingestion to reconcile the stores."
        )
    return {
        "vector": vector_count,
        "graph": graph_count,
        "relational": metadata_count,
        "changed_documents": len(changed_sources),
        "unchanged_documents": len(current_sources - changed_sources),
        "metadata_changed_documents": len(metadata_changed_sources),
        "removed_documents": len(removed_sources),
        "quarantined_documents": len(preserve_sources),
    }


def _input_fingerprint(
    source_dir: Path,
    documents: list[TextDocument],
    chunks: list[TextChunk],
    embedding_model: str,
    embedding_revision: str,
    graph_facts_path: Path,
    profile_name: str,
    full_rebuild: bool,
    allowed_entity_types: tuple[str, ...],
    allowed_predicates: tuple[str, ...],
    preserve_sources: set[str] | None,
    version_id: str | None = None,
    idempotency_scope: str | None = None,
) -> str:
    facts_path = Path(graph_facts_path)
    facts_hash = content_hash(facts_path.read_text(encoding="utf-8")) if facts_path.exists() else None
    payload = {
        "source_dir": str(Path(source_dir).resolve()),
        "documents": sorted(
            (
                document.source,
                content_hash(document.text),
                metadata_hash(document.metadata),
            )
            for document in documents
        ),
        "chunks": sorted(
            (
                chunk.source,
                chunk.chunk_index,
                content_hash(chunk.text),
                metadata_hash(chunk.metadata),
            )
            for chunk in chunks
        ),
        "embedding_model": embedding_model,
        "embedding_revision": embedding_revision,
        "graph_facts_path": str(facts_path.resolve()),
        "graph_facts_hash": facts_hash,
        "profile_name": profile_name,
        "full_rebuild": full_rebuild,
        "allowed_entity_types": sorted(allowed_entity_types),
        "allowed_predicates": sorted(allowed_predicates),
        "preserve_sources": sorted(preserve_sources or set()),
        "version_id": version_id,
        "idempotency_scope": idempotency_scope,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _same_backend_target(active: Any, staging: Any, target_attributes: tuple[str, ...]) -> bool:
    if active is None or staging is None:
        return False
    if active is staging:
        return True
    active_target = tuple(getattr(active, name, None) for name in target_attributes)
    staging_target = tuple(getattr(staging, name, None) for name in target_attributes)
    if not all(value is not None for value in (*active_target, *staging_target)):
        return False
    if target_attributes in {("db_path",), ("db_path", "collection_name")}:
        active_target = (str(Path(active_target[0]).resolve()), *active_target[1:])
        staging_target = (str(Path(staging_target[0]).resolve()), *staging_target[1:])
    return active_target == staging_target


def _run_store_step(
    job_store: SQLiteMetadataStore,
    job_id: str,
    lease_owner: str,
    store_name: str,
    operation: Callable[[], int],
    max_attempts: int,
    retry_backoff_seconds: float,
    lease_seconds: int,
) -> int:
    progress = job_store.get_ingestion_job(job_id)["stores"][store_name]
    if progress["status"] == "succeeded":
        return int(progress["item_count"] or 0)
    if progress["status"] == "quarantined":
        raise RuntimeError(f"Ingestion store {store_name} is quarantined")

    attempts = int(progress["attempts"])
    while attempts < max_attempts:
        attempts = job_store.begin_ingestion_store_attempt(
            job_id,
            store_name,
            lease_owner,
            lease_seconds,
        )
        try:
            item_count = operation()
        except Exception as error:
            status = "quarantined" if attempts >= max_attempts else "retrying"
            job_store.finish_ingestion_store_attempt(
                job_id,
                store_name,
                status,
                error_type=type(error).__name__,
            )
            if status == "quarantined":
                raise
            if retry_backoff_seconds:
                time.sleep(min(retry_backoff_seconds * (2 ** (attempts - 1)), 4.0))
        else:
            job_store.finish_ingestion_store_attempt(
                job_id,
                store_name,
                "succeeded",
                item_count=item_count,
            )
            return item_count

    job_store.finish_ingestion_store_attempt(
        job_id,
        store_name,
        "quarantined",
        error_type="RetryLimitExceeded",
    )
    raise RuntimeError(f"Ingestion store {store_name} exhausted its retry budget")


def build_hybrid_index(
    source_dir: Path,
    documents: list[TextDocument],
    chunks: list[TextChunk],
    graph_store: Neo4jGraphStore,
    vector_db_path: Path = DEFAULT_DB_PATH,
    metadata_db_path: Path = DEFAULT_METADATA_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    graph_facts_path: Path = DEFAULT_GRAPH_FACTS_PATH,
    full_rebuild: bool = False,
    profile_name: str = "general",
    allowed_entity_types: tuple[str, ...] = (),
    allowed_predicates: tuple[str, ...] = (),
    ingestion_run_id: str | None = None,
    ingestion_errors: list[dict[str, str]] | None = None,
    preserve_sources: set[str] | None = None,
    vector_backend: VectorBackend | None = None,
    metadata_backend: MetadataBackend | None = None,
    embedding_revision: str = DEFAULT_EMBEDDING_REVISION,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
    retry_backoff_seconds: float = 0.25,
    job_lease_seconds: int = 3600,
    job_store: SQLiteMetadataStore | None = None,
    staging_backends: RAGBackends | None = None,
    version_id: str | None = None,
    promote_version: Callable[[str], None] | None = None,
    idempotency_scope: str | None = None,
) -> dict[str, int | str]:
    if not 1 <= max_attempts <= 5:
        raise ValueError("Ingestion max_attempts must be between 1 and 5")
    if not 0 <= retry_backoff_seconds <= 10:
        raise ValueError("Ingestion retry backoff must be between 0 and 10 seconds")
    if not 1 <= job_lease_seconds <= 86_400:
        raise ValueError("Ingestion job lease must be between 1 and 86400 seconds")
    if staging_backends is not None:
        if not version_id or promote_version is None:
            raise ValueError("Versioned ingestion requires a version ID and promotion callback")
        if ingestion_errors or preserve_sources:
            raise ValueError("Versioned ingestion cannot promote a partial or quarantined source set")
        staged_vector_path = getattr(staging_backends.vector, "db_path", None)
        staged_collection = getattr(staging_backends.vector, "collection_name", None)
        staged_metadata_path = getattr(staging_backends.metadata, "db_path", None)
        same_default_vector_target = (
            staged_vector_path is not None
            and Path(staged_vector_path).resolve() == Path(vector_db_path).resolve()
            and staged_collection == COLLECTION_NAME
        )
        same_default_metadata_target = (
            staged_metadata_path is not None
            and Path(staged_metadata_path).resolve() == Path(metadata_db_path).resolve()
        )
        if (
            _same_backend_target(graph_store, staging_backends.graph, ("workspace_id",))
            or _same_backend_target(vector_backend, staging_backends.vector, ("db_path", "collection_name"))
            or same_default_vector_target
            or _same_backend_target(metadata_backend, staging_backends.metadata, ("db_path",))
            or same_default_metadata_target
        ):
            raise ValueError("Staging backends must not target the active index version")
        graph_store = staging_backends.graph
        vector_backend = staging_backends.vector
        metadata_backend = staging_backends.metadata
        full_rebuild = True
    elif version_id is not None or promote_version is not None:
        raise ValueError("Version ID and promotion callback require staging backends")

    run_store = SQLiteMetadataStore(metadata_db_path)
    durable_job_store = job_store or run_store
    run_id = ingestion_run_id or run_store.start_ingestion_run(profile_name, source_dir)
    job = None
    job_id = None
    lease_owner = uuid4().hex
    claimed = False
    try:
        input_hash = _input_fingerprint(
            source_dir,
            documents,
            chunks,
            embedding_model,
            embedding_revision,
            graph_facts_path,
            profile_name,
            full_rebuild,
            allowed_entity_types,
            allowed_predicates,
            preserve_sources,
            version_id,
            idempotency_scope,
        )
        if idempotency_scope:
            key_material = idempotency_key or input_hash
            scoped_key_hash = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
            resolved_idempotency_key = f"{idempotency_scope}:{scoped_key_hash}"
        else:
            resolved_idempotency_key = idempotency_key or f"sha256:{input_hash}"
        job, _ = durable_job_store.create_ingestion_job(
            resolved_idempotency_key,
            input_hash,
            profile_name,
            source_dir,
            idempotency_scope=idempotency_scope or "",
        )
        job_id = str(job["job_id"])
        if job["status"] in {"succeeded", "partial"}:
            counts = dict(job["counts"])
            counts["ingestion_run_id"] = run_id
            counts["ingestion_job_id"] = job_id
            if ingestion_errors:
                run_store.record_ingestion_errors(run_id, ingestion_errors)
            run_store.finish_ingestion_run(
                run_id,
                "partial" if ingestion_errors else "succeeded",
                counts,
            )
            return counts
        if job["status"] == "quarantined":
            raise RuntimeError("Ingestion job is quarantined; start a new reconciliation job")
        if not durable_job_store.claim_ingestion_job(
            job_id,
            lease_owner,
            job_lease_seconds,
        ):
            raise RuntimeError("Ingestion job is already claimed by another worker")
        claimed = True

        if full_rebuild and preserve_sources:
            raise ValueError(
                "A full rebuild cannot preserve quarantined sources; repair all source errors first"
            )
        counts = _build_hybrid_index_impl(
            source_dir,
            documents,
            chunks,
            graph_store,
            vector_db_path,
            metadata_db_path,
            embedding_model,
            graph_facts_path,
            full_rebuild,
            allowed_entity_types,
            allowed_predicates,
            preserve_sources,
            vector_backend,
            metadata_backend,
            embedding_revision,
            job_store=durable_job_store,
            job_id=job_id,
            lease_owner=lease_owner,
            max_attempts=max_attempts,
            retry_backoff_seconds=retry_backoff_seconds,
            lease_seconds=job_lease_seconds,
        )
        counts["documents"] = len(documents)
        counts["quarantined_documents"] = len(ingestion_errors or [])
        counts["ingestion_job_id"] = job_id
        if staging_backends is not None:
            counts["version_id"] = version_id
            _run_store_step(
                durable_job_store,
                job_id,
                lease_owner,
                "promotion",
                lambda: (promote_version(version_id), 1)[1],
                max_attempts,
                retry_backoff_seconds,
                job_lease_seconds,
            )
        else:
            durable_job_store.skip_ingestion_store(job_id, "promotion")
        durable_job_store.finish_ingestion_job(
            job_id,
            "partial" if ingestion_errors else "succeeded",
            counts,
        )
    except Exception as error:
        if ingestion_errors:
            run_store.record_ingestion_errors(run_id, ingestion_errors)
        if claimed and job_id:
            current_job = durable_job_store.get_ingestion_job(job_id)
            if current_job["status"] not in {"succeeded", "partial", "quarantined"}:
                durable_job_store.finish_ingestion_job(
                    job_id,
                    "quarantined",
                    error_type=type(error).__name__,
                )
        run_store.finish_ingestion_run(run_id, "failed", error=type(error).__name__)
        raise
    if ingestion_errors:
        run_store.record_ingestion_errors(run_id, ingestion_errors)
    counts["ingestion_run_id"] = run_id
    run_store.finish_ingestion_run(
        run_id,
        "partial" if ingestion_errors else "succeeded",
        counts,
    )
    return counts


def retrieve_hybrid(
    question: str,
    graph_store: Neo4jGraphStore,
    vector_db_path: Path = DEFAULT_DB_PATH,
    metadata_db_path: Path = DEFAULT_METADATA_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    top_k: int = 4,
    file_type: str | None = None,
    source_contains: str | None = None,
    access_context: AccessContext | None = None,
    metadata_filters: dict[str, object] | None = None,
    vector_backend: VectorBackend | None = None,
    metadata_backend: MetadataBackend | None = None,
    embedding_revision: str = DEFAULT_EMBEDDING_REVISION,
    cancellation_event: Any | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    check_cancelled(cancellation_event)
    validate_question(question)
    if top_k < 1:
        raise ValueError("top_k must be greater than zero")

    metadata_store = metadata_backend or SQLiteMetadataStore(metadata_db_path)
    metadata_filters = metadata_filters or {}
    source_allowlist = None
    if access_context is not None and access_context.enforce:
        source_allowlist = set(metadata_store.list_authorized_sources(access_context.groups))
    if file_type or source_contains or metadata_filters:
        filtered_sources = set(metadata_store.list_sources(
            file_type,
            source_contains,
            metadata_filters,
        ))
        source_allowlist = (
            filtered_sources
            if source_allowlist is None
            else source_allowlist & filtered_sources
        )
    has_filters = source_allowlist is not None
    if has_filters and not source_allowlist:
        return [], []

    where_clauses = []
    if source_allowlist is not None:
        where_clauses.append({"source": {"$in": sorted(source_allowlist)}})
    where_clauses.extend(
        {field: value} for field, value in metadata_filters.items()
    )
    where = (
        where_clauses[0]
        if len(where_clauses) == 1
        else {"$and": where_clauses} if where_clauses else None
    )
    candidate_limit = min(200, top_k * 5)
    vector_matches = (
        vector_backend.retrieve(question, candidate_limit, where)
        if vector_backend
        else retrieve(
            question,
            vector_db_path,
            embedding_model,
            candidate_limit,
            where,
            model_revision=embedding_revision,
            cancellation_event=cancellation_event,
        )
    )
    check_cancelled(cancellation_event)
    vector_ranks = {match["id"]: rank for rank, match in enumerate(vector_matches, start=1)}
    lexical_matches = metadata_store.search_lexical(
        question,
        candidate_limit,
        file_type,
        source_contains,
        source_allowlist,
        metadata_filters,
    )
    check_cancelled(cancellation_event)
    lexical_ranks = {match["id"]: rank for rank, match in enumerate(lexical_matches, start=1)}
    graph_ids = graph_store.related_chunk_ids(
        list(dict.fromkeys([*vector_ranks, *lexical_ranks])),
        question,
        limit=min(200, max(20, candidate_limit)),
        allowed_sources=source_allowlist,
        metadata_filters=metadata_filters,
    )
    check_cancelled(cancellation_event)
    graph_ranks = {identifier: rank for rank, identifier in enumerate(graph_ids, start=1)}

    candidate_ids = list(dict.fromkeys([*vector_ranks, *lexical_ranks, *graph_ranks]))
    records = metadata_store.get_chunks(
        candidate_ids,
        file_type=file_type,
        source_contains=source_contains,
        source_allowlist=source_allowlist,
        metadata_filters=metadata_filters,
    )
    check_cancelled(cancellation_event)
    vector_by_id = {match["id"]: match for match in vector_matches}
    ranked_ids = sorted(
        (identifier for identifier in candidate_ids if identifier in records),
        key=lambda identifier: (
            -sum(
                1 / (60 + ranks[identifier])
                for ranks in (vector_ranks, lexical_ranks, graph_ranks)
                if identifier in ranks
            ),
            identifier,
        ),
    )

    matches = []
    for identifier in ranked_ids[:top_k]:
        record = records[identifier]
        vector_match = vector_by_id.get(identifier, {})
        score = sum(
            1 / (60 + ranks[identifier])
            for ranks in (vector_ranks, lexical_ranks, graph_ranks)
            if identifier in ranks
        )
        matches.append({
            "id": identifier,
            "text": record["text"],
            "metadata": record["metadata"],
            "distance": vector_match.get("distance"),
            "hybrid_score": score,
            "retrieval_ranks": {
                "vector": vector_ranks.get(identifier),
                "lexical": lexical_ranks.get(identifier),
                "graph": graph_ranks.get(identifier),
            },
        })
    graph_facts = graph_store.related_facts(
        question,
        limit=min(20, max(8, top_k * 2)),
        allowed_sources=source_allowlist,
        metadata_filters=metadata_filters,
    )
    check_cancelled(cancellation_event)
    document_metadata = metadata_store.get_documents(
        list(dict.fromkeys(fact["source"] for fact in graph_facts)),
        source_allowlist=source_allowlist,
        metadata_filters=metadata_filters,
    )
    graph_facts = [
        {**fact, "metadata": document_metadata[fact["source"]]}
        for fact in graph_facts
        if fact["source"] in document_metadata
    ]
    return matches, graph_facts