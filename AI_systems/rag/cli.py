import argparse
import importlib
import json
from pathlib import Path

from dotenv import load_dotenv

from rag.answer import generate_answer
from rag.graph_store import Neo4jGraphStore
from rag.hybrid import build_hybrid_index, retrieve_hybrid
from rag.loaders import (
    LoadLimits,
    load_documents,
    make_chunks,
    scanner_from_environment,
)
from rag.metadata_store import DEFAULT_METADATA_PATH, SQLiteMetadataStore
from rag.profiles import DEFAULT_PROFILE_PATH, RAGProfile, load_profile
from rag.security import AccessContext, validate_document_access
from rag.store import DEFAULT_DB_PATH, PROJECT_ROOT


def _add_ingestion_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE_PATH)
    parser.add_argument(
        "--source", type=Path, default=PROJECT_ROOT / "data" / "knowledge_base"
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--metadata-db", type=Path, default=DEFAULT_METADATA_PATH)
    parser.add_argument("--graph-facts", type=Path)
    parser.add_argument("--embedding-model")
    parser.add_argument("--embedding-revision")
    parser.add_argument("--chunk-size", type=int)
    parser.add_argument("--chunk-overlap", type=int)
    parser.add_argument("--idempotency-key")
    parser.add_argument("--max-attempts", type=int, default=3)


def _parse_metadata_filters(
    values: list[str],
    allowed_fields: tuple[str, ...],
    parser: argparse.ArgumentParser,
) -> dict[str, object]:
    filters = {}
    for entry in values:
        field, separator, raw_value = entry.partition("=")
        if not separator or not field or not raw_value:
            parser.error(f"Invalid --metadata-filter {entry!r}; use FIELD=VALUE")
        if field not in allowed_fields:
            parser.error(
                f"Metadata field {field!r} is not filterable in the active profile"
            )
        try:
            value = json.loads(raw_value)
        except json.JSONDecodeError:
            value = raw_value
        if not isinstance(value, (str, int, float, bool)):
            parser.error("Metadata filter values must be strings, numbers, or booleans")
        filters[field] = value
    return filters


def _ingest(
    args: argparse.Namespace,
    profile: RAGProfile,
    full_rebuild: bool,
) -> dict[str, int | str]:
    embedding_model = args.embedding_model or profile.embedding_model
    embedding_revision = args.embedding_revision or profile.embedding_revision
    chunk_size = args.chunk_size if args.chunk_size is not None else profile.chunk_size
    chunk_overlap = (
        args.chunk_overlap if args.chunk_overlap is not None else profile.chunk_overlap
    )
    graph_facts_path = args.graph_facts or profile.graph_facts
    metadata_store = SQLiteMetadataStore(args.metadata_db)
    run_id = metadata_store.start_ingestion_run(profile.name, args.source)
    ingestion_errors: list[dict[str, str]] = []
    graph_store = None
    try:
        load_limits = LoadLimits.from_environment()
        for module_name in profile.adapter_modules:
            importlib.import_module(module_name)
        documents = load_documents(
            args.source,
            profile.required_metadata,
            errors=ingestion_errors,
            skip_invalid=True,
            limits=load_limits,
            scanner=scanner_from_environment(load_limits),
            adapter_modules=profile.adapter_modules,
        )
        if profile.enforce_acl:
            validate_document_access(documents)
        if full_rebuild and ingestion_errors:
            raise ValueError(
                "Full rebuild refused because one or more sources were quarantined; "
                "repair them or run incremental ingestion first"
            )
        chunks = make_chunks(documents, chunk_size, chunk_overlap)
        graph_store = Neo4jGraphStore()
    except Exception as error:
        if ingestion_errors:
            metadata_store.record_ingestion_errors(run_id, ingestion_errors)
        metadata_store.finish_ingestion_run(
            run_id,
            "failed",
            error=type(error).__name__,
        )
        raise
    try:
        counts = build_hybrid_index(
            args.source,
            documents,
            chunks,
            graph_store,
            vector_db_path=args.db,
            metadata_db_path=args.metadata_db,
            embedding_model=embedding_model,
            embedding_revision=embedding_revision,
            graph_facts_path=graph_facts_path,
            full_rebuild=full_rebuild,
            profile_name=profile.name,
            allowed_entity_types=profile.allowed_entity_types,
            allowed_predicates=profile.allowed_predicates,
            ingestion_run_id=run_id,
            ingestion_errors=ingestion_errors,
            preserve_sources={item["source"] for item in ingestion_errors},
            idempotency_key=args.idempotency_key,
            max_attempts=args.max_attempts,
        )
        return counts
    finally:
        graph_store.close()


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    parser = argparse.ArgumentParser(description="Build and query a local RAG index")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest_parser = commands.add_parser("ingest", help="Parse, chunk, embed, and index files")
    _add_ingestion_arguments(ingest_parser)
    ingest_parser.add_argument(
        "--full-rebuild",
        action="store_true",
        help="Rebuild all indexes instead of only changed documents",
    )

    reconcile_parser = commands.add_parser(
        "reconcile", help="Rebuild all stores from source documents and the active profile"
    )
    _add_ingestion_arguments(reconcile_parser)

    status_parser = commands.add_parser("status", help="Show recent ingestion runs")
    status_parser.add_argument("--metadata-db", type=Path, default=DEFAULT_METADATA_PATH)
    status_parser.add_argument("--limit", type=int, default=20)
    status_parser.add_argument(
        "--jobs",
        action="store_true",
        help="Show durable ingestion jobs and per-store progress instead of run history",
    )

    ask_parser = commands.add_parser("ask", help="Retrieve context and answer a question")
    ask_parser.add_argument("--question", required=True)
    ask_parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE_PATH)
    ask_parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    ask_parser.add_argument("--metadata-db", type=Path, default=DEFAULT_METADATA_PATH)
    ask_parser.add_argument("--embedding-model")
    ask_parser.add_argument("--embedding-revision")
    ask_parser.add_argument("--generation-model")
    ask_parser.add_argument("--generation-revision")
    ask_parser.add_argument("--top-k", type=int)
    ask_parser.add_argument("--file-type", help="Filter by extension, for example md or pdf")
    ask_parser.add_argument("--source-contains", help="Only search sources containing this text")
    ask_parser.add_argument(
        "--access-group",
        action="append",
        default=[],
        help="Trusted local group context; a hosted service must derive this from authenticated identity",
    )
    ask_parser.add_argument(
        "--metadata-filter",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="Filter by a field allowed by the active profile; may be repeated",
    )

    args = parser.parse_args()
    if args.command == "status":
        metadata_store = SQLiteMetadataStore(args.metadata_db)
        records = (
            metadata_store.list_ingestion_jobs(args.limit)
            if args.jobs
            else metadata_store.list_ingestion_runs(args.limit)
        )
        print(json.dumps(records, indent=2))
        return

    profile = load_profile(args.profile)
    if args.command in {"ingest", "reconcile"}:
        counts = _ingest(
            args,
            profile,
            full_rebuild=args.command == "reconcile" or args.full_rebuild,
        )
        print(
            f"Indexed {counts['vector']} chunks from {counts['documents']} documents "
            f"({counts['changed_documents']} changed, "
            f"{counts['metadata_changed_documents']} metadata-only, "
            f"{counts['unchanged_documents']} unchanged, {counts['removed_documents']} removed, "
            f"{counts['quarantined_documents']} quarantined); "
            f"run={counts['ingestion_run_id']}, job={counts['ingestion_job_id']}, vector={args.db}, "
            f"relational={args.metadata_db}, graph=Neo4j"
        )
        return

    metadata_filters = _parse_metadata_filters(
        args.metadata_filter,
        profile.filterable_metadata_fields,
        parser,
    )
    graph_store = Neo4jGraphStore()
    try:
        matches, graph_facts = retrieve_hybrid(
            args.question,
            graph_store,
            vector_db_path=args.db,
            metadata_db_path=args.metadata_db,
            embedding_model=args.embedding_model or profile.embedding_model,
            embedding_revision=args.embedding_revision or profile.embedding_revision,
            top_k=args.top_k if args.top_k is not None else profile.top_k,
            file_type=args.file_type,
            source_contains=args.source_contains,
            access_context=AccessContext(
                frozenset(args.access_group),
                enforce=profile.enforce_acl,
            ),
            metadata_filters=metadata_filters,
        )
    finally:
        graph_store.close()
    answer, citations = generate_answer(
        args.question,
        matches,
        args.generation_model or profile.generation_model,
        graph_facts,
        profile.domain_instruction,
        model_revision=args.generation_revision or profile.generation_revision,
        max_new_tokens=profile.generation_max_new_tokens,
    )
    print(f"\nAnswer:\n{answer}\n\nSources:")
    for citation in citations:
        print(f"[{citation['id']}] {citation['source']}")


if __name__ == "__main__":
    main()