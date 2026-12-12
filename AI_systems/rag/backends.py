from pathlib import Path
from typing import Any

import chromadb

from rag.contracts import RAGBackends
from rag.graph_store import Neo4jGraphStore
from rag.loaders import TextChunk
from rag.metadata_store import SQLiteMetadataStore
from rag.profiles import DEFAULT_EMBEDDING_REVISION
from rag.security import TenantNamespace
from rag.store import (
    DEFAULT_EMBEDDING_MODEL,
    build_index,
    retrieve,
    sync_index,
)


class ChromaVectorBackend:
    def __init__(
        self,
        db_path: Path,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        collection_name: str = "knowledge_base",
        model_revision: str = DEFAULT_EMBEDDING_REVISION,
        device: str | None = None,
    ):
        self.db_path = Path(db_path)
        self.embedding_model = embedding_model
        self.collection_name = collection_name
        self.model_revision = model_revision
        self.device = device

    def build_index(self, chunks: list[TextChunk]) -> int:
        return build_index(
            chunks,
            self.db_path,
            self.embedding_model,
            self.collection_name,
            self.model_revision,
            self.device,
        )

    def sync_index(
        self,
        chunks: list[TextChunk],
        changed_sources: set[str],
        removed_sources: set[str],
        metadata_changed_sources: set[str],
    ) -> int:
        return sync_index(
            chunks,
            changed_sources,
            removed_sources,
            self.db_path,
            self.embedding_model,
            metadata_changed_sources,
            self.collection_name,
            self.model_revision,
            self.device,
        )

    def retrieve(
        self,
        question: str,
        top_k: int,
        where: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        return retrieve(
            question,
            self.db_path,
            self.embedding_model,
            top_k,
            where,
            self.collection_name,
            self.model_revision,
            self.device,
        )

    def health_check(self) -> bool:
        client = chromadb.PersistentClient(path=str(self.db_path))
        client.list_collections()
        return True


def create_local_backends(
    namespace: TenantNamespace,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    embedding_revision: str = DEFAULT_EMBEDDING_REVISION,
) -> RAGBackends:
    return RAGBackends(
        vector=ChromaVectorBackend(
            namespace.vector_path,
            embedding_model,
            namespace.collection_name,
            embedding_revision,
        ),
        metadata=SQLiteMetadataStore(namespace.metadata_path),
        graph=Neo4jGraphStore(workspace_id=namespace.graph_workspace_id),
    )