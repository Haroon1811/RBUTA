from dataclasses import dataclass
from typing import Any, Protocol

from rag.loaders import TextChunk, TextDocument


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    subject: str
    tenant_id: str
    groups: frozenset[str]
    request_id: str


class IdentityProvider(Protocol):
    def resolve(self, request: Any) -> AuthenticatedPrincipal: ...


class EventSink(Protocol):
    def emit(self, event_name: str, attributes: dict[str, Any]) -> None: ...


class VectorBackend(Protocol):
    def health_check(self) -> bool: ...

    def build_index(self, chunks: list[TextChunk]) -> int: ...

    def sync_index(
        self,
        chunks: list[TextChunk],
        changed_sources: set[str],
        removed_sources: set[str],
        metadata_changed_sources: set[str],
    ) -> int: ...

    def retrieve(
        self,
        question: str,
        top_k: int,
        where: dict[str, Any] | None,
    ) -> list[dict[str, Any]]: ...


class MetadataBackend(Protocol):
    def health_check(self) -> bool: ...

    def get_index_state(self) -> dict[str, dict[str, object]]: ...

    def sync_index(
        self,
        source_dir: Any,
        documents: list[TextDocument],
        chunks: list[TextChunk],
        changed_sources: set[str],
        removed_sources: set[str],
    ) -> int: ...

    def replace_index(
        self,
        source_dir: Any,
        documents: list[TextDocument],
        chunks: list[TextChunk],
    ) -> int: ...

    def list_sources(self, *args: Any, **kwargs: Any) -> list[str]: ...

    def list_authorized_sources(self, groups: frozenset[str] | set[str]) -> list[str]: ...

    def search_lexical(self, *args: Any, **kwargs: Any) -> list[dict[str, object]]: ...

    def get_chunks(self, *args: Any, **kwargs: Any) -> dict[str, dict[str, object]]: ...

    def get_documents(self, *args: Any, **kwargs: Any) -> dict[str, dict[str, object]]: ...


class GraphBackend(Protocol):
    def health_check(self) -> bool: ...

    def rebuild_index(self, *args: Any, **kwargs: Any) -> int: ...

    def sync_index(self, *args: Any, **kwargs: Any) -> int: ...

    def related_chunk_ids(self, *args: Any, **kwargs: Any) -> list[str]: ...

    def related_facts(self, *args: Any, **kwargs: Any) -> list[dict[str, str]]: ...


@dataclass(frozen=True)
class RAGBackends:
    vector: VectorBackend
    metadata: MetadataBackend
    graph: GraphBackend