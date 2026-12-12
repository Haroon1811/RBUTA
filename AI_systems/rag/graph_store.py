import os
import json
import re
from pathlib import Path
from typing import Any

from rag.graph_facts import load_graph_facts
from rag.identifiers import chunk_id, document_id
from rag.loaders import TextChunk, TextDocument


WORKSPACE_ID = "ai_systems_knowledge_base"
DEFAULT_GRAPH_FACTS_PATH = Path(__file__).resolve().parents[1] / "data" / "knowledge_base" / "graph_facts.json"


class Neo4jGraphStore:
    def __init__(self, workspace_id: str = WORKSPACE_ID):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,63}", workspace_id):
            raise ValueError("Graph workspace ID must contain only letters, digits, underscores, or hyphens")
        self.workspace_id = workspace_id
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        username = os.getenv("NEO4J_USERNAME", "neo4j")
        password = os.getenv("NEO4J_PASSWORD")
        database = os.getenv("NEO4J_DATABASE", "neo4j")
        if not password:
            raise RuntimeError(
                "NEO4J_PASSWORD is required. Configure the Neo4j variables in the project .env file."
            )
        try:
            from neo4j import GraphDatabase
        except ImportError as error:
            raise RuntimeError("Install the Neo4j driver with: python -m pip install neo4j") from error

        self.database = database
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.driver.verify_connectivity()

    def close(self) -> None:
        self.driver.close()

    def health_check(self) -> bool:
        self.driver.verify_connectivity()
        return True

    def delete_workspace(self) -> None:
        with self.driver.session(database=self.database) as session:
            session.execute_write(self._delete_workspace, self.workspace_id)

    @staticmethod
    def _delete_workspace(transaction: Any, workspace_id: str) -> None:
        transaction.run(
            "MATCH (node {workspace_id: $workspace_id}) DETACH DELETE node",
            workspace_id=workspace_id,
        )

    def rebuild_index(
        self,
        documents: list[TextDocument],
        chunks: list[TextChunk],
        graph_facts_path: Path = DEFAULT_GRAPH_FACTS_PATH,
        allowed_entity_types: tuple[str, ...] = (),
        allowed_predicates: tuple[str, ...] = (),
    ) -> int:
        return self.sync_index(
            documents,
            chunks,
            changed_sources={document.source for document in documents},
            removed_sources=set(),
            graph_facts_path=graph_facts_path,
            allowed_entity_types=allowed_entity_types,
            allowed_predicates=allowed_predicates,
        )

    def sync_index(
        self,
        documents: list[TextDocument],
        chunks: list[TextChunk],
        changed_sources: set[str],
        removed_sources: set[str],
        graph_facts_path: Path = DEFAULT_GRAPH_FACTS_PATH,
        metadata_changed_sources: set[str] | None = None,
        allowed_entity_types: tuple[str, ...] = (),
        allowed_predicates: tuple[str, ...] = (),
        preserve_sources: set[str] | None = None,
    ) -> int:
        metadata_changed_sources = metadata_changed_sources or set()
        preserve_sources = preserve_sources or set()
        document_sources = {document.source for document in documents}
        facts = load_graph_facts(
            graph_facts_path,
            document_sources | preserve_sources,
            allowed_entity_types,
            allowed_predicates,
        )

        expected_chunk_ids: dict[str, set[str]] = {}
        chunk_ids_by_source: dict[str, list[str]] = {}
        for chunk in chunks:
            identifier = chunk_id(chunk.source, chunk.chunk_index)
            expected_chunk_ids.setdefault(chunk.source, set()).add(identifier)
            chunk_ids_by_source.setdefault(chunk.source, []).append(identifier)

        with self.driver.session(database=self.database) as session:
            existing_sources = {
                record["source"]
                for record in session.run(
                    "MATCH (document:Document {workspace_id: $workspace_id}) RETURN document.source AS source",
                    workspace_id=self.workspace_id,
                )
            }
            existing_chunks: dict[str, set[str]] = {}
            for record in session.run(
                "MATCH (chunk:Chunk {workspace_id: $workspace_id}) RETURN chunk.id AS id, chunk.source AS source",
                workspace_id=self.workspace_id,
            ):
                existing_chunks.setdefault(record["source"], set()).add(record["id"])

            missing_or_inconsistent = {
                source
                for source in document_sources
                if source not in existing_sources
                or existing_chunks.get(source, set()) != expected_chunk_ids.get(source, set())
            }
            sources_to_replace = (changed_sources | missing_or_inconsistent) & document_sources
            sources_to_remove = (
                removed_sources | (existing_sources - document_sources - preserve_sources)
            ) - document_sources
            sources_to_update_metadata = (
                sources_to_replace | metadata_changed_sources
            ) & document_sources

            document_rows = [
                {
                    "id": document_id(document.source),
                    "source": document.source,
                    "metadata": self._graph_properties(document.metadata),
                }
                for document in documents
                if document.source in sources_to_update_metadata
            ]
            chunk_rows = [
                {
                    "id": chunk_id(chunk.source, chunk.chunk_index),
                    "doc_id": document_id(chunk.source),
                    "source": chunk.source,
                    "metadata": self._graph_properties(chunk.metadata),
                }
                for chunk in chunks
                if chunk.source in sources_to_update_metadata
            ]
            links = [
                {"from_id": previous, "to_id": following}
                for source, identifiers in chunk_ids_by_source.items()
                if source in sources_to_replace
                for previous, following in zip(identifiers, identifiers[1:])
            ]
            session.execute_write(
                self._sync_workspace,
                list(sources_to_replace | sources_to_remove),
                document_rows,
                chunk_rows,
                links,
                facts,
            )
            count = session.run(
                "MATCH (chunk:Chunk {workspace_id: $workspace_id}) RETURN count(chunk) AS count",
                workspace_id=self.workspace_id,
            ).single()["count"]
        return count

    @staticmethod
    def _graph_properties(metadata: dict[str, Any]) -> dict[str, Any]:
        properties = {}
        for key, value in metadata.items():
            if value is None:
                continue
            if isinstance(value, (str, int, float, bool)):
                properties[key] = value
            elif isinstance(value, list) and all(
                isinstance(item, (str, int, float, bool)) for item in value
            ):
                properties[key] = value
            else:
                properties[key] = json.dumps(value, default=str)
        return properties

    def _sync_workspace(
        self,
        transaction: Any,
        sources_to_replace: list[str],
        documents: list[dict[str, str]],
        chunks: list[dict[str, Any]],
        links: list[dict[str, str]],
        facts: dict[str, list[dict[str, Any]]],
    ) -> None:
        if sources_to_replace:
            transaction.run(
                """
                MATCH (chunk:Chunk {workspace_id: $workspace_id})
                WHERE chunk.source IN $sources
                DETACH DELETE chunk
                """,
                workspace_id=self.workspace_id,
                sources=sources_to_replace,
            )
            transaction.run(
                """
                MATCH (document:Document {workspace_id: $workspace_id})
                WHERE document.source IN $sources
                DETACH DELETE document
                """,
                workspace_id=self.workspace_id,
                sources=sources_to_replace,
            )
        self._write_documents(transaction, documents)
        self._write_chunks(transaction, chunks)
        self._write_chunk_links(transaction, links)
        transaction.run(
            "MATCH (entity:Entity {workspace_id: $workspace_id}) DETACH DELETE entity",
            workspace_id=self.workspace_id,
        )
        self._write_entities(transaction, facts["entities"])
        self._write_relationships(transaction, facts["relationships"])

    def _write_documents(self, transaction: Any, documents: list[dict[str, str]]) -> None:
        transaction.run(
            """
            UNWIND $documents AS item
            MERGE (document:Document {workspace_id: $workspace_id, id: item.id})
            SET document += item.metadata
            SET document.source = item.source
            """,
            workspace_id=self.workspace_id,
            documents=documents,
        )

    def _write_chunks(self, transaction: Any, chunks: list[dict[str, Any]]) -> None:
        transaction.run(
            """
            UNWIND $chunks AS item
            MATCH (document:Document {workspace_id: $workspace_id, id: item.doc_id})
            MERGE (chunk:Chunk {workspace_id: $workspace_id, id: item.id})
            SET chunk += item.metadata
            SET chunk.source = item.source, chunk.chunk_index = item.chunk_index
            MERGE (document)-[:HAS_CHUNK]->(chunk)
            """,
            workspace_id=self.workspace_id,
            chunks=chunks,
        )

    def _write_chunk_links(self, transaction: Any, links: list[dict[str, str]]) -> None:
        transaction.run(
            """
            UNWIND $links AS item
            MATCH (previous:Chunk {workspace_id: $workspace_id, id: item.from_id})
            MATCH (following:Chunk {workspace_id: $workspace_id, id: item.to_id})
            MERGE (previous)-[:NEXT_CHUNK]->(following)
            """,
            workspace_id=self.workspace_id,
            links=links,
        )

    def _write_entities(self, transaction: Any, entities: list[dict[str, str]]) -> None:
        transaction.run(
            """
            UNWIND $entities AS item
            MERGE (entity:Entity {workspace_id: $workspace_id, key: item.key})
            SET entity.name = item.name, entity.entity_type = item.entity_type
            """,
            workspace_id=self.workspace_id,
            entities=entities,
        )

    def _write_relationships(
        self,
        transaction: Any,
        relationships: list[dict[str, str]],
    ) -> None:
        transaction.run(
            """
            UNWIND $relationships AS item
            MATCH (source:Entity {workspace_id: $workspace_id, key: item.source_key})
            MATCH (target:Entity {workspace_id: $workspace_id, key: item.target_key})
            MATCH (document:Document {workspace_id: $workspace_id, source: item.document})
            MERGE (source)-[relation:RELATED_TO {
                workspace_id: $workspace_id,
                predicate: item.predicate,
                evidence_source: item.document
            }]->(target)
            MERGE (source)-[:SUPPORTED_BY {workspace_id: $workspace_id}]->(document)
            MERGE (target)-[:SUPPORTED_BY {workspace_id: $workspace_id}]->(document)
            """,
            workspace_id=self.workspace_id,
            relationships=relationships,
        )

    def related_chunk_ids(
        self,
        seed_ids: list[str],
        question: str,
        limit: int = 20,
        allowed_sources: set[str] | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> list[str]:
        related_ids = []
        allowed_sources_param = sorted(allowed_sources) if allowed_sources is not None else None
        metadata_clause, metadata_parameters = self._metadata_filter_clause(
            "document", metadata_filters or {}
        )
        with self.driver.session(database=self.database) as session:
            if seed_ids:
                result = session.run(
                    """
                    UNWIND $seed_ids AS seed_id
                    MATCH (seed:Chunk {workspace_id: $workspace_id, id: seed_id})
                    MATCH (seed)-[:NEXT_CHUNK]-(neighbor:Chunk {workspace_id: $workspace_id})
                    MATCH (document:Document {workspace_id: $workspace_id})-[:HAS_CHUNK]->(neighbor)
                    WHERE ($allowed_sources IS NULL OR neighbor.source IN $allowed_sources)
                    """ + metadata_clause + """
                    RETURN DISTINCT neighbor.id AS chunk_id
                    ORDER BY chunk_id
                    LIMIT $limit
                    """,
                    workspace_id=self.workspace_id,
                    seed_ids=seed_ids,
                    allowed_sources=allowed_sources_param,
                    **metadata_parameters,
                    limit=limit,
                )
                related_ids.extend(record["chunk_id"] for record in result)

            result = session.run(
                """
                MATCH (entity:Entity {workspace_id: $workspace_id})
                WHERE size(entity.name) > 1
                  AND toLower($question) CONTAINS toLower(entity.name)
                MATCH (entity)-[:RELATED_TO*0..1]-(related:Entity {workspace_id: $workspace_id})
                MATCH (related)-[:SUPPORTED_BY]->(document:Document {workspace_id: $workspace_id})
                MATCH (document)-[:HAS_CHUNK]->(chunk:Chunk {workspace_id: $workspace_id})
                WHERE ($allowed_sources IS NULL OR document.source IN $allowed_sources)
                """ + metadata_clause + """
                RETURN DISTINCT chunk.id AS chunk_id
                ORDER BY chunk_id
                LIMIT $limit
                """,
                workspace_id=self.workspace_id,
                question=question,
                allowed_sources=allowed_sources_param,
                **metadata_parameters,
                limit=limit,
            )
            related_ids.extend(record["chunk_id"] for record in result)

        return list(dict.fromkeys(related_ids))[:limit]

    @staticmethod
    def _metadata_filter_clause(
        alias: str,
        metadata_filters: dict[str, object],
    ) -> tuple[str, dict[str, object]]:
        clauses = []
        parameters = {}
        for index, (field, value) in enumerate(metadata_filters.items()):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field):
                raise ValueError(f"Invalid metadata filter field: {field}")
            parameter = f"metadata_filter_{index}"
            clauses.append(f"AND {alias}.`{field}` = ${parameter}")
            parameters[parameter] = value
        return ("\n" + "\n".join(clauses)) if clauses else "", parameters

    def related_facts(
        self,
        question: str,
        limit: int = 12,
        allowed_sources: set[str] | None = None,
        metadata_filters: dict[str, object] | None = None,
    ) -> list[dict[str, str]]:
        metadata_clause, metadata_parameters = self._metadata_filter_clause(
            "document", metadata_filters or {}
        )
        with self.driver.session(database=self.database) as session:
            result = session.run(
                """
                MATCH (subject:Entity {workspace_id: $workspace_id})
                      -[relation:RELATED_TO {workspace_id: $workspace_id}]->
                      (object:Entity {workspace_id: $workspace_id})
                                MATCH (document:Document {workspace_id: $workspace_id, source: relation.evidence_source})
                                WHERE (toLower($question) CONTAINS toLower(subject.name)
                                     OR toLower($question) CONTAINS toLower(object.name))
                                    AND ($allowed_sources IS NULL OR document.source IN $allowed_sources)
                                """ + metadata_clause + """
                RETURN DISTINCT subject.name AS subject,
                       relation.predicate AS predicate,
                       object.name AS object,
                       relation.evidence_source AS source
                ORDER BY source, subject, predicate, object
                LIMIT $limit
                """,
                workspace_id=self.workspace_id,
                question=question,
                allowed_sources=sorted(allowed_sources) if allowed_sources is not None else None,
                **metadata_parameters,
                limit=limit,
            )
            return [
                {
                    "subject": record["subject"],
                    "predicate": record["predicate"],
                    "object": record["object"],
                    "source": record["source"],
                }
                for record in result
            ]