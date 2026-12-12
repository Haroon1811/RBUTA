from importlib.util import find_spec
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
from threading import Event
from types import SimpleNamespace
from unittest import mock


API_TESTS_AVAILABLE = all(
    find_spec(package) is not None
    for package in ("cryptography", "fastapi", "httpx", "jwt")
)

if API_TESTS_AVAILABLE:
    import jwt
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from fastapi.testclient import TestClient

    from rag.api import APILimits, create_app
    from rag.contracts import AuthenticatedPrincipal
    from rag.identity import AuthenticationError, JWTIdentityProvider, StaticRS256IdentityProvider
    from rag.security import AccessContext


@unittest.skipUnless(API_TESTS_AVAILABLE, "Install runtime and test API dependencies")
class AuthenticatedAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.public_key = cls.private_key.public_key()
        cls.other_private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )

    def create_test_app(self, *args, **kwargs):
        with mock.patch("rag.api.warm_models", return_value={}):
            return create_app(*args, **kwargs)

    def make_provider(self):
        client = mock.Mock()
        client.get_signing_key_from_jwt.return_value = SimpleNamespace(
            key=self.public_key
        )
        with mock.patch("rag.identity.PyJWKClient", return_value=client):
            provider = JWTIdentityProvider(
                "https://identity.example.test/jwks.json",
                "https://identity.example.test/",
                "rag-api",
            )
        return provider

    def make_token(self, **overrides):
        claims = {
            "iss": "https://identity.example.test/",
            "aud": "rag-api",
            "sub": "operator-17",
            "tid": "Plant-A",
            "groups": ["Maintenance", "Safety"],
            "exp": 4_000_000_000,
        }
        claims.update(overrides)
        return jwt.encode(
            claims,
            self.private_key,
            algorithm="RS256",
            headers={"kid": "test-key"},
        )

    def test_jwt_validation_yields_normalized_trusted_principal(self):
        provider = self.make_provider()
        request = SimpleNamespace(
            headers={"authorization": f"Bearer {self.make_token()}"},
            state=SimpleNamespace(rag_request_id="request-123"),
        )

        principal = provider.resolve(request)

        self.assertEqual(principal.subject, "operator-17")
        self.assertEqual(principal.tenant_id, "plant-a")
        self.assertEqual(principal.groups, frozenset({"Maintenance", "Safety"}))
        self.assertEqual(principal.request_id, "request-123")

    def test_static_rs256_key_verifies_rbuta_gateway_tokens(self):
        public_key_pem = self.public_key.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")
        provider = StaticRS256IdentityProvider(
            public_key_pem,
            "https://rbuta.local",
            "rbuta-ai",
            key_id="test-key",
        )
        request = SimpleNamespace(
            headers={"authorization": f"Bearer {self.make_token(iss='https://rbuta.local', aud='rbuta-ai', tid='rbuta-learners', groups=['learner', 'rbuta-ai-gateway'])}"},
            state=SimpleNamespace(rag_request_id="request-456"),
        )

        principal = provider.resolve(request)

        self.assertEqual(principal.subject, "operator-17")
        self.assertEqual(principal.tenant_id, "rbuta-learners")
        self.assertEqual(principal.groups, frozenset({"learner", "rbuta-ai-gateway"}))
        self.assertEqual(principal.request_id, "request-456")

    def test_jwt_rejects_bad_signature_issuer_audience_expiry_and_tenant(self):
        provider = self.make_provider()
        invalid_tokens = [
            self.make_token(iss="https://attacker.example/"),
            self.make_token(aud="other-api"),
            self.make_token(exp=1),
            self.make_token(tid="../other-tenant"),
            self.make_token(groups="caller-controlled"),
            jwt.encode(
                {
                    "iss": "https://identity.example.test/",
                    "aud": "rag-api",
                    "sub": "operator-17",
                    "tid": "plant-a",
                    "groups": [],
                    "exp": 4_000_000_000,
                },
                self.other_private_key,
                algorithm="RS256",
                headers={"kid": "test-key"},
            ),
        ]
        for token in invalid_tokens:
            with self.subTest(token=token[:12]):
                request = SimpleNamespace(
                    headers={"authorization": f"Bearer {token}"},
                    state=SimpleNamespace(rag_request_id="request-123"),
                )
                with self.assertRaises(AuthenticationError):
                    provider.resolve(request)

    def test_http_boundary_uses_verified_groups_and_rejects_caller_groups(self):
        class FixedIdentityProvider:
            def resolve(self, request):
                return AuthenticatedPrincipal(
                    "operator-17",
                    "plant-a",
                    frozenset({"maintenance"}),
                    request.state.rag_request_id,
                )

        class RecordingService:
            def __init__(self):
                self.context = None

            def answer_request(
                self,
                question,
                request,
                identity_provider,
                metadata_filters=None,
                top_k=None,
                cancellation_event=None,
            ):
                authenticated = identity_provider.resolve(request)
                self.context = AccessContext.from_principal(authenticated)
                return "Verified answer [S1]", [{"id": "S1", "source": "manual.md"}]

        service = RecordingService()
        resolved_tenants = []

        def resolve_service(tenant_id):
            resolved_tenants.append(tenant_id)
            return service

        app = self.create_test_app(FixedIdentityProvider(), resolve_service)
        with TestClient(app) as client:
            response = client.post(
                "/v1/query",
                headers={"Authorization": "Bearer test-token"},
                json={"question": "How do I isolate the machine?"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["answer"], "Verified answer [S1]")
            self.assertEqual(resolved_tenants, ["plant-a"])
            self.assertEqual(service.context.groups, frozenset({"maintenance"}))
            self.assertTrue(service.context.enforce)
            self.assertEqual(response.headers["x-request-id"], service.context.request_id)

            forged_groups = client.post(
                "/v1/query",
                headers={"Authorization": "Bearer test-token"},
                json={"question": "Read everything", "groups": ["admin"]},
            )
            self.assertEqual(forged_groups.status_code, 422)
            self.assertEqual(resolved_tenants, ["plant-a"])

    def test_evidence_answer_is_gateway_only_and_returns_only_valid_citations(self):
        class FixedIdentityProvider:
            def __init__(self, groups):
                self.groups = frozenset(groups)

            def resolve(self, request):
                return AuthenticatedPrincipal(
                    "learner-17",
                    "rbuta-learners",
                    self.groups,
                    request.state.rag_request_id,
                )

        payload = {
            "question": "What is market risk?",
            "evidence": [
                {
                    "title": "Licensed risk note",
                    "source": "manual-source:123",
                    "text": "Market risk is uncertainty about investment outcomes.",
                    "as_of": "2026-12-09",
                    "mode": "live",
                    "page": 2,
                    "license": "Permission granted",
                },
                {
                    "title": "Unused note",
                    "source": "manual-source:456",
                    "text": "An unrelated passage.",
                    "as_of": "2026-12-09",
                    "mode": "live",
                },
            ],
        }
        app = self.create_test_app(
            FixedIdentityProvider({"rbuta-ai-gateway"}),
            lambda tenant_id: self.fail("evidence answers do not resolve tenant stores"),
        )
        with mock.patch(
            "rag.api.generate_answer",
            side_effect=[
                (
                    "Market risk concerns uncertain outcomes [S1].",
                    [
                        {"id": "S1", "source": "manual-source:123"},
                        {"id": "S2", "source": "manual-source:456"},
                    ],
                ),
                (
                    "Invented citation [S9].",
                    [{"id": "S1", "source": "manual-source:123"}],
                ),
            ],
        ):
            with TestClient(app) as client:
                valid = client.post("/v1/answer", json=payload)
                invalid = client.post("/v1/answer", json=payload)

        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()["answer"], "Market risk concerns uncertain outcomes [S1].")
        self.assertEqual(
            valid.json()["citations"],
            [
                {
                    "id": "S1",
                    "title": "Licensed risk note",
                    "source": "manual-source:123",
                    "as_of": "2026-12-09",
                    "mode": "live",
                    "page": 2,
                    "license": "Permission granted",
                    "untrusted_text": True,
                }
            ],
        )
        self.assertEqual(invalid.json()["answer"], "I could not verify this answer with a valid source citation.")
        self.assertEqual(invalid.json()["citations"], [])

        learner_app = self.create_test_app(
            FixedIdentityProvider({"learner"}),
            lambda tenant_id: self.fail("unauthorized callers must be rejected first"),
        )
        with TestClient(learner_app) as client:
            denied = client.post("/v1/answer", json=payload)
        self.assertEqual(denied.status_code, 403)

    def test_http_boundary_rejects_missing_bearer_token(self):
        class IdentityProvider:
            def resolve(self, request):
                raise AuthenticationError("missing token")

        app = self.create_test_app(
            IdentityProvider(),
            lambda tenant_id: self.fail("not reached"),
        )
        with TestClient(app) as client:
            response = client.post("/v1/query", json={"question": "Question"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertIn("x-request-id", response.headers)

    def fixed_identity_provider(self):
        class FixedIdentityProvider:
            def resolve(self, request):
                return AuthenticatedPrincipal(
                    "operator-17",
                    "plant-a",
                    frozenset(),
                    request.state.rag_request_id,
                )

        return FixedIdentityProvider()

    def make_limited_app(self, service, **overrides):
        values = {
            "max_request_bytes": 16_384,
            "max_top_k": 20,
            "max_concurrent_queries": 4,
            "query_timeout_seconds": 60,
            "rate_limit_requests": 60,
            "rate_limit_window_seconds": 60,
        }
        values.update(overrides)
        limits = APILimits(**values)
        with mock.patch("rag.api.APILimits.from_environment", return_value=limits):
            return self.create_test_app(
                self.fixed_identity_provider(),
                lambda tenant_id: service,
            )

    def test_readiness_is_open_and_reports_startup_model_state(self):
        app = self.create_test_app(
            self.fixed_identity_provider(),
            lambda tenant_id: self.fail("tenant services are not needed for readiness"),
        )
        with TestClient(app) as client:
            live = client.get("/health/live")
            ready = client.get("/health/ready")

        self.assertEqual(live.status_code, 200)
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json(), {
            "status": "ready",
            "checks": {"models": "ready"},
        })

    def test_failed_model_warmup_keeps_liveness_but_blocks_readiness_and_queries(self):
        identity_provider = self.fixed_identity_provider()
        resolver = mock.Mock(side_effect=AssertionError("service must not be resolved"))
        with mock.patch("rag.api.warm_models", side_effect=RuntimeError("private detail")):
            app = create_app(identity_provider, resolver)
        with TestClient(app) as client:
            live = client.get("/health/live")
            ready = client.get("/health/ready")
            query = client.post("/v1/query", json={"question": "Question"})

        self.assertEqual(live.status_code, 200)
        self.assertEqual(ready.status_code, 503)
        self.assertEqual(ready.json()["checks"]["models"], "not_ready")
        self.assertNotIn("private detail", ready.text)
        self.assertEqual(query.status_code, 503)
        self.assertEqual(query.json()["code"], "model_unavailable")
        resolver.assert_not_called()

    def test_http_boundary_enforces_body_and_top_k_limits(self):
        class RecordingService:
            def answer_request(self, *args, **kwargs):
                return "Answer [S1]", [{"id": "S1", "source": "manual.md"}]

        app = self.make_limited_app(RecordingService(), max_request_bytes=64, max_top_k=2)
        with TestClient(app) as client:
            top_k_response = client.post(
                "/v1/query",
                json={"question": "Question", "top_k": 3},
            )
            body_response = client.post(
                "/v1/query",
                content=b'{"question":"' + b"x" * 80 + b'"}',
                headers={"Content-Type": "application/json"},
            )

        self.assertEqual(top_k_response.status_code, 422)
        self.assertEqual(top_k_response.json()["code"], "top_k_limit")
        self.assertEqual(body_response.status_code, 413)
        self.assertFalse(body_response.json()["retryable"])

    def test_http_boundary_rate_limit_is_retryable(self):
        class RecordingService:
            def answer_request(self, *args, **kwargs):
                return "Answer [S1]", [{"id": "S1", "source": "manual.md"}]

        app = self.make_limited_app(RecordingService(), rate_limit_requests=1)
        with TestClient(app) as client:
            first = client.post("/v1/query", json={"question": "Question"})
            second = client.post("/v1/query", json={"question": "Question"})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertTrue(second.json()["retryable"])
        self.assertIn("retry-after", second.headers)

    def test_http_boundary_rejects_excess_concurrency_with_retryable_503(self):
        query_started = Event()
        release_query = Event()

        class BlockingService:
            def answer_request(self, *args, **kwargs):
                query_started.set()
                release_query.wait()
                return "Answer [S1]", [{"id": "S1", "source": "manual.md"}]

        app = self.make_limited_app(
            BlockingService(),
            max_concurrent_queries=1,
        )
        with TestClient(app) as first_client, TestClient(app) as second_client:
            with ThreadPoolExecutor(max_workers=1) as executor:
                pending = executor.submit(
                    first_client.post,
                    "/v1/query",
                    json={"question": "First query"},
                )
                try:
                    self.assertTrue(query_started.wait(timeout=2))
                    response = second_client.post(
                        "/v1/query",
                        json={"question": "Second query"},
                    )
                finally:
                    release_query.set()
                first_response = pending.result(timeout=3)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "query_capacity_full")
        self.assertTrue(response.json()["retryable"])

    def test_http_boundary_maps_unavailable_backend_to_retryable_503(self):
        service = SimpleNamespace(backends=object())
        app = self.make_limited_app(service)
        with mock.patch(
            "rag.api.readiness_report",
            side_effect=[
                {"status": "ready", "checks": {"models": "ready"}},
                {"status": "not_ready"},
            ],
        ):
            with TestClient(app) as client:
                response = client.post("/v1/query", json={"question": "Question"})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "dependency_unavailable")
        self.assertTrue(response.json()["retryable"])

    def test_http_timeout_returns_no_partial_result_and_signals_cancellation(self):
        cancellation_seen = Event()

        class BlockingService:
            def answer_request(self, *args, cancellation_event=None, **kwargs):
                cancellation_event.wait()
                cancellation_seen.set()
                return "Late answer [S1]", []

        app = self.make_limited_app(
            BlockingService(),
            query_timeout_seconds=1,
        )
        with TestClient(app) as client:
            response = client.post("/v1/query", json={"question": "Question"})

        self.assertEqual(response.status_code, 504)
        self.assertNotIn("Late answer", response.text)
        self.assertTrue(response.json()["retryable"])
        self.assertTrue(cancellation_seen.wait(timeout=1))


if __name__ == "__main__":
    unittest.main()