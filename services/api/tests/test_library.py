from __future__ import annotations

import io
import base64
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from services.api.library import (
    ExtractedPage,
    LibraryRepository,
    LibraryService,
    SourceDraft,
    SourceKind,
    seed_starter_library,
)
from services.api.main import app

ADMIN_TOKEN = "test-library-admin-token"


@pytest.fixture
def library_client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("RBUTA_LIBRARY_ADMIN_TOKEN", ADMIN_TOKEN)
    app.state.library_service = LibraryService(LibraryRepository(str(tmp_path / "library.sqlite")))
    return TestClient(app)


def process_jobs(client: TestClient) -> list[dict[str, object]]:
    response = client.post(
        "/v1/library/jobs/process",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
    )
    assert response.status_code == 200
    return response.json()["jobs"]


def test_manual_document_is_indexed_only_after_rights_attestation(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        json={
            "source_type": "book",
            "title": "Authorized sample book excerpt",
            "content": "A diversified portfolio spreads exposure across different assets.",
            "license_name": "Permission granted by the rights holder",
            "rights_confirmed": True,
            "language": "en",
            "author": "Sample Author",
        },
    )

    assert response.status_code == 202
    source = response.json()
    assert source["mode"] == "live"
    assert source["status"] == "queued"
    assert source["license_name"] == "Permission granted by the rights holder"
    assert library_client.get("/v1/library/search", params={"q": "diversified portfolio"}).json()["sources"] == []
    jobs = process_jobs(library_client)
    assert jobs[0]["status"] == "completed"

    search = library_client.get("/v1/library/search", params={"q": "diversified portfolio"}).json()
    assert search["confidence"] == "medium"
    assert "diversified portfolio" in search["answer"]
    assert search["sources"][0]["title"] == "Authorized sample book excerpt"
    assert search["sources"][0]["license"] == "Permission granted by the rights holder"
    assert search["sources"][0]["mode"] == "live"
    assert search["sources"][0]["as_of"]
    assert search["sources"][0]["untrusted_text"] is True
    assert len(search["answer"]) <= 320
    assert library_client.get(
        "/v1/library/search",
        params={"q": "diversified portfolio", "trust_level": "official"},
    ).json()["sources"] == []
    assert library_client.get(
        "/v1/library/search",
        params={"q": "diversified portfolio", "date_from": "2999-01-01"},
    ).json()["sources"] == []
    assert library_client.get(
        "/v1/library/search",
        params={"q": "diversified portfolio", "date_from": "2026-03-02", "date_to": "2026-03-01"},
    ).status_code == 422
    assert search["retrieval"]["strategy"] == "hybrid-bm25-vector"
    assert search["retrieval"]["embedding_model"] == "rbuta-hash-v1"


def test_unlicensed_content_is_not_stored_or_retrievable(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        json={
            "source_type": "article",
            "title": "Unlicensed article",
            "content": "A unique phrase that must never enter retrieval.",
            "rights_confirmed": False,
            "source_url": "https://example.org/article",
        },
    )

    assert response.status_code == 202
    assert response.json()["mode"] == "unavailable"
    search = library_client.get(
        "/v1/library/search", params={"q": "unique phrase retrieval"}
    ).json()
    assert search["answer"] == "I don't have a reliable source for this."
    assert search["sources"] == []


def test_youtube_url_is_registered_without_fetching(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        json={
            "source_type": "transcript",
            "title": "Pending transcript",
            "source_url": "https://youtu.be/example123",
            "license_name": "Transcript permission pending",
            "rights_confirmed": False,
        },
    )

    assert response.status_code == 202
    assert response.json()["source_url"].startswith("https://")
    assert response.json()["status"] == "pending-access"


def test_pasted_transcript_uses_transcript_port(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        json={
            "source_type": "transcript",
            "title": "Authorized transcript",
            "content": "A transcript segment explains diversification and investment risk.",
            "source_url": "https://www.youtube.com/watch?v=example123",
            "license_name": "Transcript reuse permission",
            "rights_confirmed": True,
        },
    )

    assert response.status_code == 202
    process_jobs(library_client)
    search = library_client.get(
        "/v1/library/search",
        params={"q": "diversification investment risk", "source_type": "transcript"},
    ).json()
    assert search["sources"][0]["source_type"] == "transcript"
    assert search["sources"][0]["source"].startswith("https://www.youtube.com/")


def test_default_search_combines_document_and_transcript_ports(library_client: TestClient) -> None:
    for source_type, title in (("book", "Book source"), ("transcript", "Transcript source")):
        response = library_client.post(
            "/v1/library/manual",
            headers={"X-Library-Admin-Token": ADMIN_TOKEN},
            json={
                "source_type": source_type,
                "title": title,
                "content": "Diversified portfolios manage investment risk across assets.",
                "license_name": "Rights confirmed for local test",
                "rights_confirmed": True,
            },
        )
        assert response.status_code == 202

    process_jobs(library_client)

    result = library_client.get(
        "/v1/library/search", params={"q": "diversified portfolios investment risk"}
    ).json()

    assert {source["source_type"] for source in result["sources"]} == {"book", "transcript"}


def test_manual_text_file_upload_is_parsed_and_cited(library_client: TestClient) -> None:
    response = library_client.put(
        "/v1/library/manual/book/file",
        params={
            "title": "Uploaded book notes",
            "filename": "notes.txt",
            "license_name": "Original author-owned notes",
            "rights_confirmed": "true",
        },
        headers={
            "X-Library-Admin-Token": ADMIN_TOKEN,
            "Content-Type": "text/plain",
        },
        content=b"Inflation reduces the future purchasing power of money.",
    )

    assert response.status_code == 202
    process_jobs(library_client)
    search = library_client.get(
        "/v1/library/search", params={"q": "future purchasing power"}
    ).json()
    assert search["sources"][0]["source"].endswith("notes.txt")


def test_epub_upload_extracts_text_in_spine_order(library_client: TestClient) -> None:
    epub = io.BytesIO()
    with zipfile.ZipFile(epub, "w") as archive:
        archive.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>',
        )
        archive.writestr(
            "OEBPS/book.opf",
            '<package xmlns="http://www.idpf.org/2007/opf"><manifest>'
            '<item id="chapter" href="chapter.xhtml" media-type="application/xhtml+xml"/>'
            '</manifest><spine><itemref idref="chapter"/></spine></package>',
        )
        archive.writestr(
            "OEBPS/chapter.xhtml",
            "<html><body><h1>Risk and return</h1><p>Investing involves uncertainty.</p></body></html>",
        )

    response = library_client.put(
        "/v1/library/manual/book/file",
        params={
            "title": "Sample EPUB",
            "filename": "sample.epub",
            "license_name": "Authorized EPUB sample",
            "rights_confirmed": "true",
        },
        headers={
            "X-Library-Admin-Token": ADMIN_TOKEN,
            "Content-Type": "application/epub+zip",
        },
        content=epub.getvalue(),
    )

    assert response.status_code == 202
    process_jobs(library_client)
    search = library_client.get("/v1/library/search", params={"q": "risk return uncertainty"}).json()
    assert "Risk and return" in search["answer"]


def test_malformed_pdf_is_rejected_without_crashing(library_client: TestClient) -> None:
    response = library_client.put(
        "/v1/library/manual/book/file",
        params={
            "title": "Malformed PDF",
            "filename": "broken.pdf",
            "license_name": "Test license",
            "rights_confirmed": "true",
        },
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        content=b"not a PDF",
    )

    assert response.status_code == 422


def test_duplicate_upload_is_idempotent_and_visible_in_admin_preview(library_client: TestClient) -> None:
    payload = {
        "source_type": "article",
        "title": "Idempotent source",
        "content": "A unique idempotent passage for queue processing.",
        "license_name": "Test rights",
        "rights_confirmed": True,
        "trust_level": "educational",
    }
    headers = {"X-Library-Admin-Token": ADMIN_TOKEN}
    first = library_client.post("/v1/library/manual", headers=headers, json=payload).json()
    second = library_client.post("/v1/library/manual", headers=headers, json=payload).json()

    assert first["id"] == second["id"]
    assert len(library_client.get("/v1/library/jobs", headers=headers).json()["jobs"]) == 1
    process_jobs(library_client)
    preview = library_client.get(
        f"/v1/library/sources/{first['id']}/chunks", headers=headers
    ).json()
    assert preview["chunks"][0]["trust_level"] == "educational"
    assert preview["chunks"][0]["untrusted_text"] is True


def test_native_base64_file_upload_uses_the_same_queued_pipeline(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual/file",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
        json={
            "source_type": "article",
            "title": "Native upload note",
            "filename": "native.md",
            "data_base64": base64.b64encode(b"Native upload contains a unique citation pipeline phrase.").decode(),
            "license_name": "Project-authored test",
            "rights_confirmed": True,
            "trust_level": "educational",
        },
    )

    assert response.status_code == 202
    process_jobs(library_client)
    search = library_client.get(
        "/v1/library/search", params={"q": "unique citation pipeline"}
    ).json()
    assert search["sources"][0]["source"].endswith("native.md")


def test_starter_library_is_sample_labeled_and_idempotent(tmp_path) -> None:
    service = LibraryService(LibraryRepository(str(tmp_path / "starter.sqlite")))

    first_seed = seed_starter_library(service)
    second_seed = seed_starter_library(service)
    service.process_all_jobs()
    search = service.search("retrieved passages untrusted source data")

    assert len(first_seed) == len(second_seed) == 5
    assert len(service.repository.list_jobs()) == 5
    assert all(source["trust_level"] == "educational" for source in service.repository.list_sources())
    assert search["mode"] == "sample"
    assert search["sources"][0]["mode"] == "sample"


def test_existing_chunks_rebuild_missing_hybrid_indexes_on_restart(tmp_path) -> None:
    database_path = tmp_path / "legacy-library.sqlite"
    first_repository = LibraryRepository(str(database_path))
    service = LibraryService(first_repository)
    service.ingest(
        SourceDraft(
            source_type=SourceKind.BOOK,
            title="Legacy source",
            license_name="Confirmed test license",
            rights_confirmed=True,
            language="en",
        ),
        [ExtractedPage(3, "Legacy content about building a diversified portfolio.")],
    )
    first_repository.process_all_jobs()
    first_repository.close()

    connection = sqlite3.connect(database_path)
    connection.execute("DELETE FROM chunk_vectors")
    connection.execute("DELETE FROM chunks_fts")
    connection.commit()
    connection.close()

    migrated_repository = LibraryRepository(str(database_path))
    migrated_service = LibraryService(migrated_repository)
    result = migrated_service.search("diversified portfolio", SourceKind.BOOK)

    assert result["sources"][0]["page"] == 3
    assert result["retrieval"]["strategy"] == "hybrid-bm25-vector"
    assert migrated_repository._connection.execute("SELECT COUNT(*) FROM chunk_vectors").fetchone()[0] == 1
    assert migrated_repository._connection.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0] == 1


def test_search_falls_back_to_bm25_when_embedding_provider_fails() -> None:
    repository = LibraryRepository()
    service = LibraryService(repository)
    service.ingest(
        SourceDraft(
            source_type=SourceKind.BOOK,
            title="Fallback source",
            license_name="Confirmed test license",
            rights_confirmed=True,
            language="en",
        ),
        [ExtractedPage(1, "A careful approach to long-term investing.")],
    )
    repository.process_all_jobs()

    class BrokenEmbeddingProvider:
        model_name = "broken-provider"

        def fetch(self, query):
            raise RuntimeError("provider unavailable")

    repository.embedding_provider = BrokenEmbeddingProvider()
    result = service.search("long-term investing", SourceKind.BOOK)

    assert result["sources"][0]["title"] == "Fallback source"
    assert result["retrieval"]["strategy"] == "bm25-fallback"
    assert result["retrieval"]["bm25_rank"] == 1
    assert result["retrieval"]["vector_rank"] is None


def test_manual_intake_requires_admin_token(library_client: TestClient) -> None:
    response = library_client.post(
        "/v1/library/manual",
        json={
            "source_type": "article",
            "title": "No token",
            "content": "This should not be stored.",
        },
    )

    assert response.status_code == 401


def test_low_confidence_search_fails_closed(library_client: TestClient) -> None:
    result = library_client.get(
        "/v1/library/search", params={"q": "no matching source"}
    ).json()

    assert result["answer"] == "I don't have a reliable source for this."
    assert result["confidence"] == "low"
    assert result["mode"] == "unavailable"