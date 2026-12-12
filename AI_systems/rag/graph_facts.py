import json
from pathlib import Path
from typing import Any


def load_graph_facts(
    path: Path,
    document_sources: set[str],
    allowed_entity_types: tuple[str, ...] | list[str] = (),
    allowed_predicates: tuple[str, ...] | list[str] = (),
) -> dict[str, list[dict[str, Any]]]:
    path = Path(path)
    if not path.exists():
        return {"entities": [], "relationships": []}

    with path.open("r", encoding="utf-8") as graph_file:
        facts = json.load(graph_file)
    if not isinstance(facts, dict):
        raise ValueError("Graph facts must be a JSON object")

    entities = facts.get("entities", [])
    relationships = facts.get("relationships", [])
    if not isinstance(entities, list) or not isinstance(relationships, list):
        raise ValueError("Graph facts 'entities' and 'relationships' must be arrays")

    normalized_entities = []
    entity_keys = set()
    for entity in entities:
        if not isinstance(entity, dict) or not isinstance(entity.get("name"), str):
            raise ValueError("Each graph entity needs a string 'name'")
        name = entity["name"].strip()
        if not name:
            raise ValueError("Graph entity names cannot be empty")
        key = name.casefold()
        entity_keys.add(key)
        normalized_entities.append({
            "name": name,
            "key": key,
            "entity_type": str(entity.get("type", "concept")),
        })
        if allowed_entity_types and normalized_entities[-1]["entity_type"] not in allowed_entity_types:
            raise ValueError(
                f"Graph entity type is not allowed by the active profile: "
                f"{normalized_entities[-1]['entity_type']}"
            )

    normalized_relationships = []
    for relationship in relationships:
        if not isinstance(relationship, dict):
            raise ValueError("Each graph relationship must be a JSON object")
        source = str(relationship.get("source", "")).strip()
        target = str(relationship.get("target", "")).strip()
        predicate = str(relationship.get("predicate", "")).strip()
        document = str(relationship.get("document", "")).replace("\\", "/")
        if source.casefold() not in entity_keys or target.casefold() not in entity_keys:
            raise ValueError(f"Relationship references an undeclared entity: {source} -> {target}")
        if not predicate:
            raise ValueError("Graph relationship predicates cannot be empty")
        if allowed_predicates and predicate not in allowed_predicates:
            raise ValueError(
                f"Graph predicate is not allowed by the active profile: {predicate}"
            )
        if document not in document_sources:
            raise ValueError(f"Graph relationship references an unknown document: {document}")
        normalized_relationships.append({
            "source_key": source.casefold(),
            "target_key": target.casefold(),
            "predicate": predicate,
            "document": document,
        })

    return {"entities": normalized_entities, "relationships": normalized_relationships}