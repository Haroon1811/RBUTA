import os
from pathlib import Path
import tempfile
import unittest
import uuid

from rag.identifiers import chunk_id
from rag.loaders import TextChunk, TextDocument
from rag.security import TenantNamespace


RUN_LIVE_CONTRACTS = os.environ.get("RAG_RUN_LIVE_CONTRACT_TESTS") == "1"


@unittest.skipUnless(RUN_LIVE_CONTRACTS, "Set RAG_RUN_LIVE_CONTRACT_TESTS=1 to run live service tests")
class LiveBackendContractTests(unittest.TestCase):
    def test_chroma_persists_and_retrieves_with_pinned_embedding(self):
        from rag.backends import ChromaVectorBackend
        from rag.profiles import load_profile

        profile = load_profile(Path("profiles/general.json"))
        with tempfile.TemporaryDirectory() as temporary_directory:
            backend = ChromaVectorBackend(
                Path(temporary_directory),
                profile.embedding_model,
                "contract_test",
                profile.embedding_revision,
            )
            chunk = TextChunk(
                "Machine isolation procedure disconnects the main power switch.",
                "safety.md",
                0,
                {"file_type": ".md"},
            )
            self.assertEqual(backend.build_index([chunk]), 1)
            matches = backend.retrieve("How do I isolate the machine?", 1, None)
            self.assertEqual(matches[0]["id"], chunk_id(chunk.source, chunk.chunk_index))
            self.assertTrue(backend.health_check())

    def test_chroma_tenant_reconcile_delete_and_error_are_isolated(self):
        from rag.backends import ChromaVectorBackend
        from rag.profiles import load_profile

        profile = load_profile(Path("profiles/general.json"))
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            alpha_namespace = TenantNamespace.create("tenant-alpha", root)
            beta_namespace = TenantNamespace.create("tenant-beta", root)
            alpha = ChromaVectorBackend(
                alpha_namespace.vector_path,
                profile.embedding_model,
                alpha_namespace.collection_name,
                profile.embedding_revision,
            )
            beta = ChromaVectorBackend(
                beta_namespace.vector_path,
                profile.embedding_model,
                beta_namespace.collection_name,
                profile.embedding_revision,
            )

            def make_chunk(text):
                return TextChunk(text, "shared.md", 0, {"file_type": ".md"})

            self.assertEqual(alpha.build_index([make_chunk("alpha original")]), 1)
            self.assertEqual(beta.build_index([make_chunk("beta original")]), 1)
            identifier = chunk_id("shared.md", 0)
            self.assertEqual(alpha.retrieve("question", 1, None)[0]["text"], "alpha original")
            self.assertEqual(beta.retrieve("question", 1, None)[0]["text"], "beta original")

            self.assertEqual(
                alpha.sync_index([make_chunk("alpha reconciled")], {"shared.md"}, set(), set()),
                1,
            )
            self.assertEqual(alpha.retrieve("question", 1, None)[0]["text"], "alpha reconciled")
            self.assertEqual(beta.retrieve("question", 1, None)[0]["text"], "beta original")

            self.assertEqual(alpha.sync_index([], set(), {"shared.md"}, set()), 0)
            with self.assertRaisesRegex(RuntimeError, "index is empty"):
                alpha.retrieve("question", 1, None)
            self.assertEqual(beta.retrieve("question", 1, None)[0]["id"], identifier)

    def test_neo4j_scopes_data_to_workspace_and_cleans_up(self):
        from rag.graph_store import Neo4jGraphStore
        from rag.profiles import DEFAULT_GRAPH_FACTS_PATH

        workspace = f"contract_{uuid.uuid4().hex[:24]}"
        graph = Neo4jGraphStore(workspace_id=workspace)
        source = f"contract-{uuid.uuid4().hex[:8]}.md"
        document = TextDocument("Contract test content", source, {"file_type": ".md"})
        chunk = TextChunk(document.text, source, 0, document.metadata)
        try:
            self.assertEqual(
                graph.rebuild_index(
                    [document],
                    [chunk],
                    DEFAULT_GRAPH_FACTS_PATH.with_name("nonexistent-contract-facts.json"),
                ),
                1,
            )
            self.assertTrue(graph.health_check())
            with graph.driver.session(database=graph.database) as session:
                scoped_count = session.run(
                    "MATCH (chunk:Chunk {workspace_id: $workspace_id}) "
                    "RETURN count(chunk) AS count",
                    workspace_id=workspace,
                ).single()["count"]
                other_count = session.run(
                    "MATCH (chunk:Chunk {workspace_id: $workspace_id}) "
                    "RETURN count(chunk) AS count",
                    workspace_id=f"{workspace}_other",
                ).single()["count"]
            self.assertEqual(scoped_count, 1)
            self.assertEqual(other_count, 0)
        finally:
            with graph.driver.session(database=graph.database) as session:
                session.run(
                    "MATCH (node {workspace_id: $workspace_id}) DETACH DELETE node",
                    workspace_id=workspace,
                )
            graph.close()

    def test_neo4j_tenant_reconcile_delete_and_error_are_isolated(self):
        from rag.graph_store import DEFAULT_GRAPH_FACTS_PATH, Neo4jGraphStore

        alpha_workspace = f"contract_{uuid.uuid4().hex[:16]}"
        beta_workspace = f"contract_{uuid.uuid4().hex[:16]}"
        alpha = Neo4jGraphStore(workspace_id=alpha_workspace)
        beta = Neo4jGraphStore(workspace_id=beta_workspace)
        source = "shared.md"
        facts_path = DEFAULT_GRAPH_FACTS_PATH.with_name("nonexistent-tenant-facts.json")

        def make_document(marker):
            document = TextDocument(
                f"content for {marker}",
                source,
                {"file_type": ".md", "marker": marker},
            )
            return document, TextChunk(document.text, source, 0, document.metadata)

        def read_marker(graph):
            with graph.driver.session(database=graph.database) as session:
                records = list(session.run(
                    "MATCH (document:Document {workspace_id: $workspace_id}) "
                    "RETURN document.marker AS marker",
                    workspace_id=graph.workspace_id,
                ))
            return [record["marker"] for record in records]

        try:
            alpha_document, alpha_chunk = make_document("alpha original")
            beta_document, beta_chunk = make_document("beta original")
            self.assertEqual(
                alpha.rebuild_index([alpha_document], [alpha_chunk], facts_path),
                1,
            )
            self.assertEqual(
                beta.rebuild_index([beta_document], [beta_chunk], facts_path),
                1,
            )
            identifier = chunk_id(source, 0)
            alpha_updated, alpha_updated_chunk = make_document("alpha reconciled")
            self.assertEqual(
                alpha.sync_index(
                    [alpha_updated],
                    [alpha_updated_chunk],
                    {source},
                    set(),
                    facts_path,
                ),
                1,
            )
            self.assertEqual(read_marker(alpha), ["alpha reconciled"])
            self.assertEqual(read_marker(beta), ["beta original"])

            with tempfile.TemporaryDirectory() as temporary_directory:
                invalid_facts = Path(temporary_directory) / "invalid.json"
                invalid_facts.write_text("{", encoding="utf-8")
                with self.assertRaises(ValueError):
                    alpha.sync_index(
                        [alpha_updated],
                        [alpha_updated_chunk],
                        {source},
                        set(),
                        invalid_facts,
                    )
            self.assertEqual(read_marker(alpha), ["alpha reconciled"])
            self.assertEqual(read_marker(beta), ["beta original"])

            self.assertEqual(alpha.sync_index([], [], set(), {source}, facts_path), 0)
            self.assertEqual(read_marker(alpha), [])
            self.assertEqual(read_marker(beta), ["beta original"])
            self.assertEqual(identifier, chunk_id(source, 0))
        finally:
            alpha.delete_workspace()
            beta.delete_workspace()
            alpha.close()
            beta.close()


if __name__ == "__main__":
    unittest.main()