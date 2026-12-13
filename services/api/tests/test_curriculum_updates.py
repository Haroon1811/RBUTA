from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.api.curriculum_updates import (
    OFFICIAL_LISTINGS,
    CurriculumUpdateRepository,
    CurriculumUpdateService,
    parse_official_listing,
)
from services.api.main import app

ADMIN_TOKEN = "test-curriculum-sync-token"


RBI_LISTING = """
<html><body>
<strong>Dec 10, 2026</strong>
<a href="NotificationUser.aspx?Id=13785&amp;Mode=0">Reserve Bank of India Circular on Sample Controls, 2026</a>
<a href="https://attacker.example/notice">External material that must be ignored</a>
</body></html>
"""

SEBI_LISTING = """
<html><body><table>
<tr><td>Dec 09, 2026</td><td><a href="/legal/circulars/dec-2026/sample-update.html">Review of a Sample Securities Market Framework</a></td></tr>
</table></body></html>
"""

NISM_LISTING = """
<html><body>
<a href="/news/nism-financial-literacy-update/">NISM financial literacy learning update for investors</a>
</body></html>
"""


def fixture_listing(source) -> str:
    if source.authority == "RBI":
        return RBI_LISTING
    if source.authority == "SEBI":
        return SEBI_LISTING
    return NISM_LISTING


def test_official_listing_parser_keeps_only_allowlisted_metadata() -> None:
    rbi = next(source for source in OFFICIAL_LISTINGS if source.authority == "RBI")
    updates = parse_official_listing(rbi, RBI_LISTING)

    assert len(updates) == 1
    assert updates[0]["authority"] == "RBI"
    assert updates[0]["published_at"] == "2026-12-10"
    assert updates[0]["source_url"] == (
        "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13785&Mode=0"
    )
    assert "content" not in updates[0]


def test_sync_persists_cited_updates_without_copying_source_text() -> None:
    repository = CurriculumUpdateRepository(":memory:")
    service = CurriculumUpdateService(repository, fixture_listing)
    try:
        first = service.sync()
        second = service.sync()
        feed = service.feed()
    finally:
        repository.close()

    assert first["errors"] == []
    assert second["errors"] == []
    assert len(feed["updates"]) == 3
    assert {item["authority"] for item in feed["updates"]} == {"RBI", "SEBI", "NISM"}
    assert all("title" in item and "source_url" in item for item in feed["updates"])
    assert all("content" not in item and "body" not in item for item in feed["updates"])
    assert feed["mode"] == "live"


def test_sync_reports_partial_source_failures() -> None:
    def fetch_listing(source) -> str:
        if source.authority == "RBI":
            raise ValueError("listing changed")
        return fixture_listing(source)

    repository = CurriculumUpdateRepository(":memory:")
    try:
        result = CurriculumUpdateService(repository, fetch_listing).sync()
        feed = repository.feed()
    finally:
        repository.close()

    assert result["results"] == [
        {"authority": "SEBI", "updates_seen": 1},
        {"authority": "NISM", "updates_seen": 1},
    ]
    assert result["errors"] == [{"authority": "RBI", "error": "listing changed"}]
    assert {item["authority"] for item in feed["updates"]} == {"SEBI", "NISM"}
    assert next(item for item in feed["sources"] if item["authority"] == "RBI")["error"] == "listing changed"


def test_source_failure_keeps_last_successful_sync_time() -> None:
    repository = CurriculumUpdateRepository(":memory:")
    try:
        CurriculumUpdateService(repository, fixture_listing).sync()

        def fail_listing(source) -> str:
            if source.authority == "RBI":
                raise ValueError("temporary source error")
            return SEBI_LISTING

        CurriculumUpdateService(repository, fail_listing).sync()
        rbi_status = next(
            item for item in repository.feed()["sources"] if item["authority"] == "RBI"
        )
    finally:
        repository.close()

    assert rbi_status["synced_at"] is not None
    assert rbi_status["error"] == "temporary source error"


@pytest.fixture
def curriculum_client(monkeypatch) -> TestClient:
    monkeypatch.setenv("RBUTA_LIBRARY_ADMIN_TOKEN", ADMIN_TOKEN)
    previous = app.state.curriculum_update_service
    repository = CurriculumUpdateRepository(":memory:")
    app.state.curriculum_update_service = CurriculumUpdateService(repository, fixture_listing)
    try:
        yield TestClient(app)
    finally:
        app.state.curriculum_update_service = previous
        repository.close()


def test_curriculum_feed_is_public_and_sync_requires_admin(curriculum_client: TestClient) -> None:
    assert curriculum_client.get("/v1/curriculum/updates").status_code == 200
    assert curriculum_client.post("/v1/curriculum/updates/sync").status_code == 401

    synced = curriculum_client.post(
        "/v1/curriculum/updates/sync",
        headers={"X-Library-Admin-Token": ADMIN_TOKEN},
    )

    assert synced.status_code == 200
    assert len(curriculum_client.get("/v1/curriculum/updates").json()["updates"]) == 3
