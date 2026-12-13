from unittest import mock

import pytest
import httpx
from fastapi.testclient import TestClient

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from services.api.ai_gateway import GroundedAnswer, RAGGateway
from services.api.auth import AccountRepository
from services.api.build import BuildRepository
from services.api.library import ExtractedPage, LibraryRepository, LibraryService, SourceDraft, SourceKind
from services.api.main import app

client = TestClient(app)


@pytest.fixture
def account_client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("RBUTA_PRIVACY_NOTICE_VERSION", "test-v1")
    original_account_repository = app.state.account_repository
    original_build_repository = app.state.build_repository
    original_library_service = app.state.library_service
    original_rag_gateway = app.state.rag_gateway
    account_path = str(tmp_path / "accounts.sqlite3")
    repository = AccountRepository(account_path)
    build_repository = BuildRepository(account_path)
    library_repository = LibraryRepository(str(tmp_path / "library.sqlite3"))
    app.state.account_repository = repository
    app.state.build_repository = build_repository
    app.state.library_service = LibraryService(library_repository)
    app.state.rag_gateway = None
    yield TestClient(app)
    repository.close()
    build_repository.close()
    library_repository.close()
    app.state.account_repository = original_account_repository
    app.state.build_repository = original_build_repository
    app.state.library_service = original_library_service
    app.state.rag_gateway = original_rag_gateway


def test_account_registration_requires_current_privacy_notice(account_client: TestClient) -> None:
    base_payload = {
        "email": "Reader@example.org",
        "password": "long-enough-demo-passphrase",
        "privacy_notice_accepted": True,
    }
    stale = account_client.post(
        "/v1/auth/register",
        json={**base_payload, "privacy_notice_version": "old"},
    )
    assert stale.status_code == 409

    current = account_client.post(
        "/v1/auth/register",
        json={**base_payload, "privacy_notice_version": "test-v1", "role": "admin"},
    )
    assert current.status_code == 201
    result = current.json()
    assert result["account"]["email"] == "reader@example.org"
    assert result["account"]["role"] == "learner"
    assert result["token_type"] == "bearer"
    assert "password" not in result["account"]

    authenticated = account_client.get(
        "/v1/auth/me",
        headers={"Authorization": f"Bearer {result['access_token']}"},
    )
    assert authenticated.status_code == 200
    assert authenticated.json()["account"]["id"] == result["account"]["id"]


def test_account_must_accept_current_privacy_notice(account_client: TestClient, monkeypatch) -> None:
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "notice-update@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    ).json()
    headers = {"Authorization": f"Bearer {registration['access_token']}"}
    monkeypatch.setenv("RBUTA_PRIVACY_NOTICE_VERSION", "test-v2")

    rejected = account_client.put(
        "/v1/auth/privacy-notice",
        headers=headers,
        json={"privacy_notice_version": "test-v1", "privacy_notice_accepted": True},
    )
    assert rejected.status_code == 409

    accepted = account_client.put(
        "/v1/auth/privacy-notice",
        headers=headers,
        json={"privacy_notice_version": "test-v2", "privacy_notice_accepted": True},
    )
    assert accepted.status_code == 200
    assert accepted.json()["account"]["privacy_notice_version"] == "test-v2"


def test_account_export_logout_and_deletion(account_client: TestClient) -> None:
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "privacy@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    ).json()
    token = registration["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert account_client.get("/v1/build/paper", headers=headers).status_code == 200
    paper_order = account_client.post(
        "/v1/build/paper/orders", headers=headers, json={"side": "buy", "quantity": 1}
    )
    assert paper_order.status_code == 200
    assert account_client.put(
        "/v1/build/challenges", headers=headers, json={"challenge_id": "risk-checklist"}
    ).status_code == 200

    exported = account_client.get("/v1/auth/export", headers=headers)
    assert exported.status_code == 200
    assert exported.json()["email"] == "privacy@example.org"
    assert len(exported.json()["sessions"]) == 1
    assert "password_hash" not in exported.json()
    assert "token_hash" not in exported.json()
    assert len(exported.json()["build"]["paper_trades"]) == 1
    assert exported.json()["build"]["build_challenges"][0]["challenge_id"] == "risk-checklist"

    assert account_client.post("/v1/auth/logout", headers=headers).status_code == 204
    assert account_client.get("/v1/auth/me", headers=headers).status_code == 401

    login = account_client.post(
        "/v1/auth/login",
        json={"email": "PRIVACY@example.org", "password": "long-enough-demo-passphrase"},
    ).json()
    deletion = account_client.request(
        "DELETE",
        "/v1/auth/me",
        headers={"Authorization": f"Bearer {login['access_token']}"},
        json={"password": "long-enough-demo-passphrase"},
    )
    assert deletion.status_code == 204
    deleted_build_data = app.state.build_repository.export_account(registration["account"]["id"])
    assert deleted_build_data["paper_account"] is None
    assert deleted_build_data["paper_trades"] == []
    assert deleted_build_data["build_challenges"] == []
    assert account_client.post(
        "/v1/auth/login",
        json={"email": "privacy@example.org", "password": "long-enough-demo-passphrase"},
    ).status_code == 401


def test_account_database_survives_repository_restart(tmp_path) -> None:
    database_path = str(tmp_path / "accounts.sqlite3")
    first = AccountRepository(database_path)
    account = first.create_account("persist@example.org", "long-enough-demo-passphrase", "v1")
    first.close()

    reopened = AccountRepository(database_path)
    assert reopened.get_account(account["id"])["email"] == "persist@example.org"
    reopened.close()


def test_learning_pathway_refuses_uncited_progress_and_tracks_cited_topics(
    account_client: TestClient,
) -> None:
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "pathway@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    ).json()
    headers = {"Authorization": f"Bearer {registration['access_token']}"}

    unavailable = account_client.get(
        "/v1/learn/pathway", params={"topic": "market risk"}, headers=headers
    ).json()
    assert unavailable["lesson"]["sources"] == []
    assert unavailable["progress"] is None
    assert account_client.put(
        "/v1/learn/progress",
        headers=headers,
        json={"topic": "market risk", "status": "completed"},
    ).status_code == 409

    service = app.state.library_service
    service.ingest(
        SourceDraft(
            source_type=SourceKind.ARTICLE,
            title="Authorized market risk note",
            license_name="Local test permission",
            rights_confirmed=True,
            language="en",
        ),
        [ExtractedPage(None, "Market risk means uncertainty about possible investment outcomes.")],
    )
    service.process_all_jobs()

    sourced = account_client.get(
        "/v1/learn/pathway", params={"topic": "market risk"}, headers=headers
    ).json()
    assert sourced["lesson"]["sources"][0]["title"] == "Authorized market risk note"
    assert sourced["generation"].startswith("retrieval-only")
    saved = account_client.put(
        "/v1/learn/progress",
        headers=headers,
        json={"topic": "Market Risk", "status": "completed"},
    )
    assert saved.status_code == 200
    assert saved.json()["progress"]["topic"] == "market risk"
    exported = account_client.get("/v1/auth/export", headers=headers).json()
    assert exported["learning_progress"][0]["status"] == "completed"


def test_news_only_learning_pathway_filters_to_news_articles(account_client: TestClient) -> None:
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "news-pathway@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    ).json()
    headers = {"Authorization": f"Bearer {registration['access_token']}"}
    service = app.state.library_service
    phrase = "A historical bond market report records a sudden yield change."
    for source_type, title, trust_level in (
        (SourceKind.ARTICLE, "Historical news report", "news"),
        (SourceKind.ARTICLE, "Educational article", "educational"),
        (SourceKind.BOOK, "News-marked book", "news"),
    ):
        service.ingest(
            SourceDraft(
                source_type=source_type,
                title=title,
                license_name="Local test permission",
                rights_confirmed=True,
                language="en",
                trust_level=trust_level,
            ),
            [ExtractedPage(None, phrase)],
        )
    service.process_all_jobs()

    news_only = account_client.get(
        "/v1/learn/pathway",
        params={"topic": "historical bond market yield", "news_only": "true"},
        headers=headers,
    )
    all_sources = account_client.get(
        "/v1/learn/pathway",
        params={"topic": "historical bond market yield"},
        headers=headers,
    )

    assert news_only.status_code == 200
    assert [source["title"] for source in news_only.json()["lesson"]["sources"]] == [
        "Historical news report"
    ]
    assert {source["title"] for source in all_sources.json()["lesson"]["sources"]} == {
        "Historical news report",
        "Educational article",
        "News-marked book",
    }


def test_learning_pathway_uses_rag_gateway_only_after_cited_retrieval(
    account_client: TestClient, monkeypatch
) -> None:
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "ai-pathway@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    ).json()
    headers = {"Authorization": f"Bearer {registration['access_token']}"}

    class FakeGateway:
        def __init__(self):
            self.calls = []

        def answer(self, question, results, account_id):
            self.calls.append((question, results, account_id))
            citation = dict(results[0]["citation"])
            citation["id"] = "S1"
            return GroundedAnswer("A cited explanation [S1].", [citation])

    gateway = FakeGateway()
    app.state.rag_gateway = gateway
    unavailable = account_client.get(
        "/v1/learn/pathway", params={"topic": "market risk"}, headers=headers
    ).json()
    assert unavailable["generation"].startswith("retrieval-only")
    assert gateway.calls == []

    service = app.state.library_service
    service.ingest(
        SourceDraft(
            source_type=SourceKind.ARTICLE,
            title="Authorized market risk note",
            license_name="Local test permission",
            rights_confirmed=True,
            language="en",
        ),
        [ExtractedPage(None, "Market risk means uncertainty about possible investment outcomes.")],
    )
    service.process_all_jobs()
    monkeypatch.setenv("RBUTA_PRIVACY_NOTICE_VERSION", "test-v2")
    stale_notice = account_client.get(
        "/v1/learn/pathway", params={"topic": "market risk"}, headers=headers
    ).json()
    assert stale_notice["lesson"]["sources"]
    assert stale_notice["generation"].startswith("retrieval-only")
    assert gateway.calls == []

    accepted = account_client.put(
        "/v1/auth/privacy-notice",
        headers=headers,
        json={"privacy_notice_version": "test-v2", "privacy_notice_accepted": True},
    )
    assert accepted.status_code == 200
    generated = account_client.get(
        "/v1/learn/pathway", params={"topic": "market risk"}, headers=headers
    ).json()

    assert generated["lesson"]["answer"] == "A cited explanation [S1]."
    assert generated["lesson"]["sources"][0]["title"] == "Authorized market risk note"
    assert generated["generation"] == "AI_systems local RAG; citations validated"
    assert gateway.calls[0][0] == "market risk"
    assert gateway.calls[0][2] == registration["account"]["id"]


def test_ai_gateway_sends_only_retrieved_evidence_with_short_lived_token() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_key_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    gateway = RAGGateway(
        "http://ai:8001",
        private_key_pem,
        "https://rbuta.local",
        "rbuta-ai",
        "rbuta-learners",
        "rbuta-ai-1",
    )
    result = {
        "excerpt": "Risk describes uncertainty in outcomes.",
        "citation": {
            "title": "Licensed risk note",
            "source": "manual-source:123",
            "as_of": "2026-12-09",
            "mode": "live",
            "page": 2,
            "license": "Permission granted",
            "untrusted_text": True,
        },
        "score": 1.0,
        "retrieval": {"embedding_model": "local"},
    }
    response = httpx.Response(
        200,
        json={
            "answer": "Risk describes uncertainty [S1].",
            "citations": [{"id": "S1", "source": "manual-source:123"}],
        },
        request=httpx.Request("POST", "http://ai:8001/v1/answer"),
    )

    with mock.patch("services.api.ai_gateway.httpx.post", return_value=response) as post:
        answer = gateway.answer("market risk", [result], "account-123")

    assert answer is not None
    assert answer.answer == "Risk describes uncertainty [S1]."
    assert answer.citations[0]["source"] == "manual-source:123"
    request = post.call_args.kwargs
    assert request["json"] == {
        "question": "market risk",
        "evidence": [
            {
                "title": "Licensed risk note",
                "source": "manual-source:123",
                "text": "Risk describes uncertainty in outcomes.",
                "as_of": "2026-12-09",
                "mode": "live",
                "page": 2,
                "license": "Permission granted",
            }
        ],
    }
    token = request["headers"]["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(
        token,
        private_key.public_key(),
        algorithms=["RS256"],
        issuer="https://rbuta.local",
        audience="rbuta-ai",
    )
    assert claims["sub"] == "account-123"
    assert claims["tid"] == "rbuta-learners"
    assert claims["groups"] == ["learner", "rbuta-ai-gateway"]
    assert claims["exp"] - claims["iat"] == 60


def test_health_and_synthetic_market_provenance() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    readiness = client.get("/health/ready")
    assert readiness.status_code == 200
    assert readiness.json() == {
        "status": "ready",
        "checks": {"library": "ok", "accounts": "ok", "build": "ok", "research": "ok"},
    }

    response = client.get("/v1/market/demo")
    assert response.status_code == 200
    sample = response.json()
    assert sample["symbol"] == "DEMO"
    assert sample["synthetic"] is True
    assert sample["corporate_action_adjusted"] is True
    assert sample["source"]
    assert sample["as_of"]
    assert sample["mode"] == "sample"


def test_readiness_fails_when_a_repository_is_unavailable(monkeypatch) -> None:
    class UnavailableRepository:
        @staticmethod
        def health_check() -> bool:
            return False

    monkeypatch.setattr(app.state, "account_repository", UnavailableRepository())
    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "status": "not_ready",
        "checks": {"library": "ok", "accounts": "unavailable", "build": "ok", "research": "ok"},
    }


def test_synthetic_history_exposes_raw_and_adjusted_bars() -> None:
    response = client.get("/v1/market/history")
    assert response.status_code == 200
    history = response.json()
    assert history["synthetic"] is True
    assert history["mode"] == "sample"
    assert len(history["bars"]) == 240
    assert history["bars"][0]["date"] == "2005-01-31"
    assert history["bars"][-1]["date"] == "2024-12-31"
    assert history["bars"][0]["raw_close"] != history["bars"][0]["adjusted_close"]
    assert all(bar["mode"] == "sample" for bar in history["bars"])
    assert all(
        action["source"] and action["mode"] == "sample" and action["as_of"] == "2025-01-01"
        for action in history["corporate_actions"]
    )
    assert history["data_quality"] == {"valid": True, "issues": []}


def test_market_endpoint_reports_pending_access_without_sample_data(monkeypatch) -> None:
    monkeypatch.setenv("RBUTA_MARKET_DATA_MODE", "unavailable")

    response = client.get("/v1/market/demo")

    assert response.status_code == 200
    assert response.json() == {
        "data": None,
        "source": "market-data-live",
        "mode": "unavailable",
        "as_of": None,
        "status": "pending-access",
        "detail": "Source access is pending.",
    }


def test_learning_fails_closed_without_retrieved_source() -> None:
    response = client.get("/v1/learn")
    assert response.status_code == 200
    assert response.json() == {
        "answer": "I don't have a reliable source for this yet.",
        "confidence": "low",
        "sources": [],
        "as_of": None,
        "mode": "unavailable",
    }


def test_learning_fallback_is_localized_in_hindi() -> None:
    response = client.get("/v1/learn", params={"lang": "hi"})
    assert response.status_code == 200
    assert response.json()["answer"] == "मेरे पास अभी इसका कोई विश्वसनीय स्रोत नहीं है।"
    assert response.json()["confidence"] == "low"
    assert response.json()["sources"] == []


def test_calculator_is_code_computed_and_bounded() -> None:
    response = client.post(
        "/v1/calculator/sip",
        json={"monthly_amount": 1000, "annual_rate_percent": 0, "months": 12},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["projected_value_inr"] == 12000
    assert result["illustrative_only"] is True
    assert result["source"]
    assert result["as_of"]
    assert result["mode"] == "sample"

    assert client.post(
        "/v1/calculator/sip",
        json={"monthly_amount": 1000, "annual_rate_percent": 0, "months": 1201},
    ).status_code == 422


def test_build_calculators_portfolios_and_sample_views() -> None:
    goal = client.post(
        "/v1/build/calculators/goal",
        json={"goal_amount": 12000, "annual_rate_percent": 0, "months": 12},
    )
    assert goal.status_code == 200
    assert goal.json()["required_monthly_amount_inr"] == 1000
    assert goal.json()["illustrative_only"] is True

    portfolios = client.get("/v1/build/portfolios")
    assert portfolios.status_code == 200
    assert portfolios.json()["mode"] == "sample"
    assert all(
        sum(item["weight_percent"] for item in portfolio["allocations"]) == 100
        for portfolio in portfolios.json()["portfolios"]
    )

    plan = client.post(
        "/v1/build/plan",
        json={"portfolio_id": "balanced-mix", "amount": 100000},
    )
    assert plan.status_code == 200
    assert sum(item["target_amount_inr"] for item in plan.json()["allocations"]) == 100000
    assert plan.json()["mode"] == "sample"

    watchlist = client.get("/v1/build/watchlist")
    assert watchlist.status_code == 200
    assert watchlist.json()["items"][0]["synthetic"] is True
    assert watchlist.json()["items"][0]["mode"] == "sample"

    replay = client.post(
        "/v1/build/scenario",
        json={
            "amount": 1000,
            "start": "2005-01-01",
            "end": "2005-12-31",
            "strategy": "monthly",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["observations"] == 12
    assert replay.json()["synthetic"] is True


def test_paper_trading_and_challenges_require_account_and_use_virtual_funds(
    account_client: TestClient,
) -> None:
    notice = account_client.get("/v1/privacy/notice").json()
    assert any("paper-trade" in item for item in notice["data_collected"])
    assert account_client.get("/v1/build/paper").status_code == 401
    registration = account_client.post(
        "/v1/auth/register",
        json={
            "email": "builder@example.org",
            "password": "long-enough-demo-passphrase",
            "privacy_notice_version": "test-v1",
            "privacy_notice_accepted": True,
        },
    )
    assert registration.status_code == 201
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}

    paper = account_client.get("/v1/build/paper", headers=headers)
    assert paper.status_code == 200
    assert paper.json()["real_money"] is False
    assert paper.json()["cash_inr"] == 100000

    order = account_client.post(
        "/v1/build/paper/orders",
        headers=headers,
        json={"side": "buy", "quantity": 2},
    )
    assert order.status_code == 200
    assert order.json()["holdings"][0]["symbol"] == "DEMO"
    assert order.json()["holdings"][0]["quantity"] == 2
    assert "Fictional DEMO" in order.json()["symbol_source"]
    assert account_client.post(
        "/v1/build/paper/orders",
        headers=headers,
        json={"side": "sell", "quantity": 3},
    ).status_code == 422

    challenge = account_client.put(
        "/v1/build/challenges",
        headers=headers,
        json={"challenge_id": "risk-checklist"},
    )
    assert challenge.status_code == 200
    assert challenge.json()["challenges"][0]["completed"] is True
    assert challenge.json()["leaderboard"] == "unavailable"