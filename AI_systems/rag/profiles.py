import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE_PATH = PROJECT_ROOT / "profiles" / "general.json"
DEFAULT_GRAPH_FACTS_PATH = PROJECT_ROOT / "data" / "knowledge_base" / "graph_facts.json"
DEFAULT_EVALUATION_DATASET = PROJECT_ROOT / "data" / "evaluation" / "rag_eval.json"
DEFAULT_EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DEFAULT_GENERATION_REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
DEFAULT_GENERATION_MAX_NEW_TOKENS = 128


@dataclass(frozen=True)
class RAGProfile:
    name: str
    chunk_size: int
    chunk_overlap: int
    embedding_model: str
    generation_model: str
    top_k: int
    graph_facts: Path
    evaluation_dataset: Path
    domain_instruction: str
    required_metadata: tuple[str, ...]
    adapter_modules: tuple[str, ...]
    filterable_metadata_fields: tuple[str, ...]
    allowed_entity_types: tuple[str, ...]
    allowed_predicates: tuple[str, ...]
    enforce_acl: bool
    evaluation_gates: dict[str, float]
    embedding_revision: str = DEFAULT_EMBEDDING_REVISION
    generation_revision: str = DEFAULT_GENERATION_REVISION
    generation_max_new_tokens: int = DEFAULT_GENERATION_MAX_NEW_TOKENS


_PROFILE_FIELDS = {
    "name",
    "chunk_size",
    "chunk_overlap",
    "embedding_model",
    "embedding_revision",
    "generation_model",
    "generation_revision",
    "generation_max_new_tokens",
    "top_k",
    "graph_facts",
    "evaluation_dataset",
    "domain_instruction",
    "required_metadata",
    "adapter_modules",
    "filterable_metadata_fields",
    "allowed_entity_types",
    "allowed_predicates",
    "enforce_acl",
    "evaluation_gates",
}
_EVALUATION_GATE_NAMES = {
    "mean_source_recall",
    "citation_validation_rate",
    "abstention_accuracy",
}


def _resolve_path(value: str | None, default: Path) -> Path:
    if value is None:
        return default
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_profile(path: Path = DEFAULT_PROFILE_PATH) -> RAGProfile:
    path = Path(path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    with path.open("r", encoding="utf-8") as profile_file:
        values = json.load(profile_file)
    if not isinstance(values, dict):
        raise ValueError("A RAG profile must be a JSON object")

    unknown_fields = set(values) - _PROFILE_FIELDS
    if unknown_fields:
        raise ValueError(f"Unknown profile fields: {', '.join(sorted(unknown_fields))}")
    name = values.get("name", path.stem)
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Profile name must be a non-empty string")

    chunk_size = values.get("chunk_size", 900)
    chunk_overlap = values.get("chunk_overlap", 150)
    top_k = values.get("top_k", 4)
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool) or chunk_size < 1:
        raise ValueError("Profile chunk_size must be a positive integer")
    if not isinstance(chunk_overlap, int) or not 0 <= chunk_overlap < chunk_size:
        raise ValueError("Profile chunk_overlap must be between zero and chunk_size - 1")
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise ValueError("Profile top_k must be a positive integer")

    list_fields = (
        "required_metadata",
        "adapter_modules",
        "filterable_metadata_fields",
        "allowed_entity_types",
        "allowed_predicates",
    )
    normalized_lists = {}
    for field in list_fields:
        entries = values.get(field, [])
        if not isinstance(entries, list) or not all(
            isinstance(entry, str) and entry.strip() for entry in entries
        ):
            raise ValueError(f"Profile {field} must be an array of non-empty strings")
        normalized_lists[field] = tuple(dict.fromkeys(entry.strip() for entry in entries))

    if any(
        not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field)
        for field in normalized_lists["filterable_metadata_fields"]
    ):
        raise ValueError("Profile filterable_metadata_fields must be simple field names")

    evaluation_gates = values.get("evaluation_gates", {})
    if not isinstance(evaluation_gates, dict) or any(
        not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1
        for value in evaluation_gates.values()
    ):
        raise ValueError("Profile evaluation_gates values must be between zero and one")
    unknown_gates = set(evaluation_gates) - _EVALUATION_GATE_NAMES
    if unknown_gates:
        raise ValueError(f"Unknown evaluation gates: {', '.join(sorted(unknown_gates))}")
    enforce_acl = values.get("enforce_acl", False)
    if not isinstance(enforce_acl, bool):
        raise ValueError("Profile enforce_acl must be a boolean")
    if enforce_acl and "access_groups" not in normalized_lists["required_metadata"]:
        raise ValueError(
            "ACL-enforced profiles must require access_groups metadata"
        )

    for field in ("embedding_model", "generation_model"):
        value = values.get(field, "default")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Profile {field} must be a non-empty string")
    for field, default in (
        ("embedding_revision", DEFAULT_EMBEDDING_REVISION),
        ("generation_revision", DEFAULT_GENERATION_REVISION),
    ):
        revision = values.get(field, default)
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError(f"Profile {field} must be a 40-character commit SHA")
    generation_max_new_tokens = values.get(
        "generation_max_new_tokens", DEFAULT_GENERATION_MAX_NEW_TOKENS
    )
    if (
        not isinstance(generation_max_new_tokens, int)
        or isinstance(generation_max_new_tokens, bool)
        or not 1 <= generation_max_new_tokens <= 512
    ):
        raise ValueError("Profile generation_max_new_tokens must be between 1 and 512")
    domain_instruction = values.get("domain_instruction", "")
    if not isinstance(domain_instruction, str):
        raise ValueError("Profile domain_instruction must be a string")

    return RAGProfile(
        name=name.strip(),
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_model=values.get(
            "embedding_model", "sentence-transformers/all-MiniLM-L6-v2"
        ),
        embedding_revision=values.get("embedding_revision", DEFAULT_EMBEDDING_REVISION),
        generation_model=values.get(
            "generation_model", "Qwen/Qwen3-0.6B"
        ),
        generation_revision=values.get("generation_revision", DEFAULT_GENERATION_REVISION),
        generation_max_new_tokens=generation_max_new_tokens,
        top_k=top_k,
        graph_facts=_resolve_path(values.get("graph_facts"), DEFAULT_GRAPH_FACTS_PATH),
        evaluation_dataset=_resolve_path(
            values.get("evaluation_dataset"), DEFAULT_EVALUATION_DATASET
        ),
        domain_instruction=values.get("domain_instruction", ""),
        required_metadata=normalized_lists["required_metadata"],
        adapter_modules=normalized_lists["adapter_modules"],
        filterable_metadata_fields=normalized_lists["filterable_metadata_fields"],
        allowed_entity_types=normalized_lists["allowed_entity_types"],
        allowed_predicates=normalized_lists["allowed_predicates"],
        enforce_acl=enforce_acl,
        evaluation_gates={key: float(value) for key, value in evaluation_gates.items()},
    )