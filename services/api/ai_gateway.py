from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

import httpx


ABSTENTION = "I could not find this in the provided evidence."


@dataclass(frozen=True)
class GroundedAnswer:
    answer: str
    citations: list[dict[str, object]]


class RAGGateway:
    def __init__(
        self,
        base_url: str,
        private_key: str,
        issuer: str,
        audience: str,
        tenant_id: str,
        key_id: str,
        timeout_seconds: float = 65,
    ):
        parsed_url = urlsplit(base_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise ValueError("RBUTA_AI_BASE_URL must be an HTTP(S) URL")
        if parsed_url.username or parsed_url.password or parsed_url.query or parsed_url.fragment:
            raise ValueError("RBUTA_AI_BASE_URL must not contain credentials or query data")
        if parsed_url.scheme == "http" and parsed_url.hostname not in {
            "ai",
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise ValueError("Non-local AI gateway URLs must use HTTPS")
        if not issuer.strip() or not audience.strip() or not tenant_id.strip() or not key_id.strip():
            raise ValueError("AI gateway issuer, audience, tenant, and key ID are required")
        if not 1 <= timeout_seconds <= 120:
            raise ValueError("AI gateway timeout must be between 1 and 120 seconds")
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

            signing_key = serialization.load_pem_private_key(
                private_key.replace("\\n", "\n").encode("utf-8"),
                password=None,
            )
        except Exception as error:
            raise ValueError("AI gateway signing key must be an unencrypted RSA private key") from error
        if not isinstance(signing_key, RSAPrivateKey):
            raise ValueError("AI gateway signing key must be an RSA private key")

        self.base_url = base_url.rstrip("/")
        self.private_key = signing_key
        self.issuer = issuer
        self.audience = audience
        self.tenant_id = tenant_id
        self.key_id = key_id
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(cls) -> RAGGateway | None:
        base_url = os.getenv("RBUTA_AI_BASE_URL", "").strip()
        if not base_url:
            return None

        try:
            import jwt
        except ImportError as error:
            raise RuntimeError("Install the PyJWT crypto extra to enable RBUTA AI") from error

        key_file = os.getenv("RBUTA_AI_JWT_PRIVATE_KEY_FILE", "").strip()
        private_key = os.getenv("RBUTA_AI_JWT_PRIVATE_KEY", "")
        if key_file:
            private_key = Path(key_file).expanduser().read_text(encoding="utf-8")
        if not private_key.strip():
            raise RuntimeError("RBUTA AI is enabled but its JWT signing key is not configured")
        try:
            timeout_seconds = float(os.getenv("RBUTA_AI_TIMEOUT_SECONDS", "65"))
        except ValueError as error:
            raise RuntimeError("RBUTA_AI_TIMEOUT_SECONDS must be numeric") from error

        return cls(
            base_url=base_url,
            private_key=private_key,
            issuer=os.getenv("RBUTA_AI_JWT_ISSUER", "https://rbuta.local"),
            audience=os.getenv("RBUTA_AI_JWT_AUDIENCE", "rbuta-ai"),
            tenant_id=os.getenv("RBUTA_AI_TENANT_ID", "rbuta-learners"),
            key_id=os.getenv("RBUTA_AI_JWT_KEY_ID", "rbuta-ai-1"),
            timeout_seconds=timeout_seconds,
        )

    def answer(
        self,
        question: str,
        results: list[dict[str, object]],
        account_id: str,
    ) -> GroundedAnswer | None:
        evidence: list[dict[str, object]] = []
        source_citations: dict[str, dict[str, object]] = {}
        for result in results[:5]:
            citation = result.get("citation")
            excerpt = result.get("excerpt")
            if not isinstance(citation, dict) or not isinstance(excerpt, str) or not excerpt.strip():
                continue
            source = citation.get("source")
            if not isinstance(source, str) or not source:
                continue
            source_citations[source] = citation
            evidence.append(
                {
                    "title": str(citation.get("title") or source)[:240],
                    "source": source[:2048],
                    "text": excerpt[:1600],
                    "as_of": str(citation.get("as_of") or "")[:40],
                    "mode": str(citation.get("mode") or ""),
                    "page": citation.get("page"),
                    "license": citation.get("license"),
                }
            )
        if not evidence or not account_id:
            return None

        import jwt

        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {
                "iss": self.issuer,
                "aud": self.audience,
                "sub": account_id,
                "tid": self.tenant_id,
                "groups": ["learner", "rbuta-ai-gateway"],
                "iat": now,
                "nbf": now - timedelta(seconds=2),
                "exp": now + timedelta(seconds=60),
                "jti": secrets.token_urlsafe(18),
            },
            self.private_key,
            algorithm="RS256",
            headers={"kid": self.key_id},
        )
        try:
            response = httpx.post(
                f"{self.base_url}/v1/answer",
                json={"question": question, "evidence": evidence},
                headers={"Authorization": f"Bearer {token}"},
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            return None

        answer = payload.get("answer") if isinstance(payload, dict) else None
        raw_citations = payload.get("citations") if isinstance(payload, dict) else None
        if not isinstance(answer, str) or not isinstance(raw_citations, list):
            return None
        if answer == ABSTENTION:
            return GroundedAnswer(answer, [])

        mentioned_ids = {
            match.upper() for match in re.findall(r"\[(S\d+)\]", answer, re.IGNORECASE)
        }
        if not mentioned_ids:
            return None

        citations_by_id: dict[str, dict[str, object]] = {}
        for raw_citation in raw_citations:
            if not isinstance(raw_citation, dict):
                return None
            citation_id = str(raw_citation.get("id", "")).upper()
            source = raw_citation.get("source")
            if not re.fullmatch(r"S\d+", citation_id) or not isinstance(source, str):
                return None
            source_citation = source_citations.get(source)
            if source_citation is None:
                return None
            citations_by_id[citation_id] = {
                **source_citation,
                "id": citation_id,
            }
        if not mentioned_ids.issubset(citations_by_id):
            return None

        return GroundedAnswer(
            answer,
            [citations_by_id[citation_id] for citation_id in sorted(mentioned_ids)],
        )