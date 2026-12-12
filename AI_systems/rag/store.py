import json
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore, RLock
from typing import Any

from rag.identifiers import chunk_id, document_id
from rag.model_runtime import (
    cancellable_semaphore,
    check_cancelled,
    configure_torch_runtime,
    model_device,
    positive_int_setting,
)
from rag.profiles import DEFAULT_EMBEDDING_REVISION

import chromadb
from sentence_transformers import SentenceTransformer


COLLECTION_NAME = "knowledge_base"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "chroma_db"
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_EMBEDDER_LOAD_LOCK = RLock()
_EMBEDDING_SEMAPHORE = BoundedSemaphore(
    positive_int_setting("RAG_EMBEDDING_CONCURRENCY", 1, 16)
)
_EMBEDDING_BATCH_SIZE = positive_int_setting("RAG_EMBEDDING_BATCH_SIZE", 32, 256)


@lru_cache(maxsize=1)
def _cached_embedder(
    embedding_model: str,
    model_revision: str,
    device: str,
) -> SentenceTransformer:
    configure_torch_runtime()
    return SentenceTransformer(
        embedding_model,
        revision=model_revision,
        device=device,
    )


def _get_embedder(
    embedding_model: str,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
    device: str | None = None,
) -> SentenceTransformer:
    with _EMBEDDER_LOAD_LOCK:
        return _cached_embedder(embedding_model, model_revision, device or model_device())


def _encode(
    embedder: SentenceTransformer,
    texts: list[str],
    *,
    cancellation_event: Any | None = None,
    **kwargs: Any,
) -> Any:
    with cancellable_semaphore(_EMBEDDING_SEMAPHORE, cancellation_event):
        result = embedder.encode(texts, **kwargs)
        check_cancelled(cancellation_event)
        return result


def build_index(
    chunks: list[Any],
    db_path: Path = DEFAULT_DB_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    collection_name: str = COLLECTION_NAME,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
    device: str | None = None,
) -> int:
    if not chunks:
        raise ValueError("There are no chunks to index")

    db_path = Path(db_path)
    db_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(db_path))
    existing_names = {
        item if isinstance(item, str) else item.name
        for item in client.list_collections()
    }
    if collection_name in existing_names:
        client.delete_collection(collection_name)

    collection = _create_collection(client, embedding_model, collection_name, model_revision)
    _add_chunks(collection, chunks, embedding_model, model_revision, device)
    return collection.count()


def sync_index(
    chunks: list[Any],
    changed_sources: set[str],
    removed_sources: set[str],
    db_path: Path = DEFAULT_DB_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    metadata_changed_sources: set[str] | None = None,
    collection_name: str = COLLECTION_NAME,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
    device: str | None = None,
) -> int:
    metadata_changed_sources = metadata_changed_sources or set()
    db_path = Path(db_path)
    db_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(db_path))
    existing_names = {
        item if isinstance(item, str) else item.name
        for item in client.list_collections()
    }
    current_sources = {chunk.source for chunk in chunks}
    needs_rebuild = collection_name not in existing_names

    if not needs_rebuild:
        collection = client.get_collection(collection_name)
        collection_metadata = collection.metadata or {}
        if (
            collection_metadata.get("embedding_model") != embedding_model
            or collection_metadata.get("embedding_revision") != model_revision
        ):
            needs_rebuild = True
        else:
            sources_to_replace = changed_sources | removed_sources
            old_ids = set()
            if sources_to_replace:
                old_records = collection.get(
                    where={"source": {"$in": list(sources_to_replace)}},
                    include=["metadatas"],
                )
                old_ids = set(old_records["ids"])
            expected_count = collection.count() - len(old_ids) + sum(
                chunk.source in changed_sources for chunk in chunks
            )
            if expected_count != len(chunks):
                needs_rebuild = True

    if needs_rebuild:
        if collection_name in existing_names:
            client.delete_collection(collection_name)
        collection = _create_collection(
            client, embedding_model, collection_name, model_revision
        )
        changed_sources = current_sources
        removed_sources = set()
        metadata_changed_sources = set()
    else:
        collection = client.get_collection(collection_name)
        sources_to_replace = changed_sources | removed_sources
        if sources_to_replace:
            collection.delete(where={"source": {"$in": list(sources_to_replace)}})

    changed_chunks = [chunk for chunk in chunks if chunk.source in changed_sources]
    if changed_chunks:
        _add_chunks(collection, changed_chunks, embedding_model, model_revision, device)
    metadata_chunks = [
        chunk for chunk in chunks
        if chunk.source in metadata_changed_sources and chunk.source not in changed_sources
    ]
    for batch_start in range(0, len(metadata_chunks), 64):
        batch = metadata_chunks[batch_start:batch_start + 64]
        collection.update(
            ids=[chunk_id(chunk.source, chunk.chunk_index) for chunk in batch],
            metadatas=[_chroma_metadata(chunk) for chunk in batch],
        )
    return collection.count()


def _create_collection(
    client: Any,
    embedding_model: str,
    collection_name: str = COLLECTION_NAME,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
) -> Any:
    return client.create_collection(
        name=collection_name,
        metadata={
            "hnsw:space": "cosine",
            "embedding_model": embedding_model,
            "embedding_revision": model_revision,
        },
    )


def _add_chunks(
    collection: Any,
    chunks: list[Any],
    embedding_model: str,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
    device: str | None = None,
) -> None:
    embedder = _get_embedder(embedding_model, model_revision, device)

    for batch_start in range(0, len(chunks), _EMBEDDING_BATCH_SIZE):
        batch = chunks[batch_start:batch_start + _EMBEDDING_BATCH_SIZE]
        embeddings = _encode(
            embedder,
            [chunk.text for chunk in batch],
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()
        collection.add(
            ids=[chunk_id(chunk.source, chunk.chunk_index) for chunk in batch],
            embeddings=embeddings,
            documents=[chunk.text for chunk in batch],
            metadatas=[_chroma_metadata(chunk) for chunk in batch],
        )


def _chroma_metadata(chunk: Any) -> dict[str, str | int | float | bool]:
    values = {
        **chunk.metadata,
        "doc_id": document_id(chunk.source),
        "source": chunk.source,
        "chunk_index": chunk.chunk_index,
        "file_type": Path(chunk.source).suffix.lower(),
    }
    return {
        key: value if isinstance(value, (str, int, float, bool)) else json.dumps(value, default=str)
        for key, value in values.items()
        if value is not None
    }


def retrieve(
    question: str,
    db_path: Path = DEFAULT_DB_PATH,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    top_k: int = 4,
    where: dict[str, Any] | None = None,
    collection_name: str = COLLECTION_NAME,
    model_revision: str = DEFAULT_EMBEDDING_REVISION,
    device: str | None = None,
    cancellation_event: Any | None = None,
) -> list[dict[str, Any]]:
    check_cancelled(cancellation_event)
    if top_k < 1:
        raise ValueError("top_k must be greater than zero")

    client = chromadb.PersistentClient(path=str(db_path))
    existing_names = {
        item if isinstance(item, str) else item.name
        for item in client.list_collections()
    }
    if collection_name not in existing_names:
        raise RuntimeError("No index found. Run the ingest command first.")
    collection = client.get_collection(collection_name)
    if collection.count() == 0:
        raise RuntimeError("The index is empty. Run the ingest command first.")
    metadata = collection.metadata or {}
    if (
        metadata.get("embedding_model") != embedding_model
        or metadata.get("embedding_revision") != model_revision
    ):
        raise RuntimeError("Embedding model revision mismatch. Reconcile the index before querying.")

    embedder = _get_embedder(embedding_model, model_revision, device)
    query_embedding = _encode(
        embedder,
        [question],
        normalize_embeddings=True,
        cancellation_event=cancellation_event,
    )[0].tolist()
    query_options = {}
    if where:
        query_options["where"] = where
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
        **query_options,
    )

    matches = []
    for identifier, text, metadata, distance in zip(
        results["ids"][0],
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        matches.append({
            "id": identifier,
            "text": text,
            "metadata": metadata,
            "distance": distance,
        })
    return matches