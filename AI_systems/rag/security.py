from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import Any

from rag.contracts import AuthenticatedPrincipal


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TENANT_DATA_DIR = PROJECT_ROOT / "data" / "tenants"


@dataclass(frozen=True)
class TenantNamespace:
    tenant_id: str
    key: str
    data_dir: Path

    @classmethod
    def create(
        cls,
        tenant_id: str,
        data_dir: Path = DEFAULT_TENANT_DATA_DIR,
    ) -> "TenantNamespace":
        normalized = tenant_id.strip().casefold()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", normalized):
            raise ValueError("Tenant ID must be 1-128 letters, digits, dots, underscores, or hyphens")
        key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]
        return cls(normalized, key, Path(data_dir) / key)

    @property
    def vector_path(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def metadata_path(self) -> Path:
        return self.data_dir / "metadata.sqlite3"

    @property
    def graph_workspace_id(self) -> str:
        return f"tenant_{self.key}"

    @property
    def collection_name(self) -> str:
        return f"kb_{self.key}"

@dataclass(frozen=True)
class AccessContext:
    groups: frozenset[str] = frozenset()
    enforce: bool = True
    tenant_id: str = "default"
    subject: str = "local"
    request_id: str = "local"

    def __post_init__(self) -> None:
        normalized_groups = frozenset(
            group.strip().casefold()
            for group in self.groups
            if isinstance(group, str) and group.strip()
        )
        object.__setattr__(self, "groups", normalized_groups)
        if not isinstance(self.enforce, bool):
            raise ValueError("AccessContext enforce must be a boolean")
        if not self.tenant_id.strip() or not self.subject.strip() or not self.request_id.strip():
            raise ValueError("Access context tenant, subject, and request IDs must be non-empty")

    @classmethod
    def from_principal(cls, principal: AuthenticatedPrincipal) -> "AccessContext":
        return cls(
            groups=principal.groups,
            enforce=True,
            tenant_id=principal.tenant_id,
            subject=principal.subject,
            request_id=principal.request_id,
        )


def validate_document_access(documents: list[Any]) -> None:
    for document in documents:
        groups = document.metadata.get("access_groups")
        if isinstance(groups, str):
            groups = [groups]
        if not isinstance(groups, (list, tuple, set)) or not groups or not all(
            isinstance(group, str) and group.strip() for group in groups
        ):
            raise ValueError(
                f"Document {document.source} needs one or more non-empty access_groups"
            )