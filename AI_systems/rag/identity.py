import os
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt import PyJWKClient

from rag.contracts import AuthenticatedPrincipal, IdentityProvider
from rag.security import TenantNamespace


class AuthenticationError(ValueError):
    pass


def _bearer_token(request: Any) -> str:
    headers = getattr(request, "headers", {})
    getlist = getattr(headers, "getlist", None)
    if callable(getlist) and len(getlist("authorization")) != 1:
        raise AuthenticationError("A single bearer token is required")
    parts = headers.get("authorization", "").split()
    if len(parts) != 2 or parts[0].casefold() != "bearer" or len(parts[1]) > 16384:
        raise AuthenticationError("A valid bearer token is required")
    return parts[1]


def _principal_from_claims(
    request: Any,
    claims: Any,
    tenant_claim: str,
    groups_claim: str,
) -> AuthenticatedPrincipal:
    if not isinstance(claims, dict):
        raise AuthenticationError("Bearer token claims must be an object")

    subject = claims.get("sub")
    tenant_id = claims.get(tenant_claim)
    groups = claims.get(groups_claim, [])
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 512:
        raise AuthenticationError("Bearer token has an invalid subject claim")
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise AuthenticationError("Bearer token has no valid tenant claim")
    try:
        normalized_tenant_id = TenantNamespace.create(tenant_id).tenant_id
    except ValueError as error:
        raise AuthenticationError("Bearer token has an invalid tenant claim") from error
    if not isinstance(groups, list) or len(groups) > 256 or any(
        not isinstance(group, str) or not group.strip() or len(group) > 256
        for group in groups
    ):
        raise AuthenticationError("Bearer token has invalid group claims")

    state = getattr(request, "state", None)
    request_id = getattr(state, "rag_request_id", None)
    if not isinstance(request_id, str) or not request_id:
        request_id = secrets.token_hex(16)
    return AuthenticatedPrincipal(
        subject=subject,
        tenant_id=normalized_tenant_id,
        groups=frozenset(groups),
        request_id=request_id,
    )


class JWTIdentityProvider:
    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str,
        *,
        tenant_claim: str = "tid",
        groups_claim: str = "groups",
        leeway_seconds: int = 0,
    ):
        parsed_jwks_url = urlsplit(jwks_url)
        if parsed_jwks_url.scheme != "https" or not parsed_jwks_url.netloc:
            raise ValueError("JWT_JWKS_URL must be an HTTPS URL")
        if not issuer.strip() or not audience.strip():
            raise ValueError("JWT issuer and audience must be configured")
        if not tenant_claim.strip() or not groups_claim.strip():
            raise ValueError("JWT tenant and groups claim names must be non-empty")
        if not 0 <= leeway_seconds <= 60:
            raise ValueError("JWT leeway must be between 0 and 60 seconds")

        self.issuer = issuer
        self.audience = audience
        self.tenant_claim = tenant_claim
        self.groups_claim = groups_claim
        self.leeway_seconds = leeway_seconds
        self._jwks_client = PyJWKClient(
            jwks_url,
            cache_jwk_set=True,
            lifespan=300,
            timeout=5,
        )

    @classmethod
    def from_environment(cls) -> IdentityProvider:
        public_key_file = os.environ.get("JWT_PUBLIC_KEY_FILE")
        if public_key_file:
            required = {
                "JWT_ISSUER": os.environ.get("JWT_ISSUER"),
                "JWT_AUDIENCE": os.environ.get("JWT_AUDIENCE"),
            }
            missing = [name for name, value in required.items() if not value]
            if missing:
                raise RuntimeError("Missing authentication settings: " + ", ".join(missing))
            try:
                leeway_seconds = int(os.environ.get("JWT_LEEWAY_SECONDS", "0"))
            except ValueError as error:
                raise RuntimeError("JWT_LEEWAY_SECONDS must be an integer") from error
            try:
                public_key = Path(public_key_file).expanduser().read_text(encoding="utf-8")
            except OSError as error:
                raise RuntimeError("JWT_PUBLIC_KEY_FILE could not be read") from error
            return StaticRS256IdentityProvider(
                public_key,
                required["JWT_ISSUER"],
                required["JWT_AUDIENCE"],
                tenant_claim=os.environ.get("JWT_TENANT_CLAIM", "tid"),
                groups_claim=os.environ.get("JWT_GROUPS_CLAIM", "groups"),
                leeway_seconds=leeway_seconds,
                key_id=os.environ.get("JWT_KEY_ID"),
            )

        required = {
            "JWT_JWKS_URL": os.environ.get("JWT_JWKS_URL"),
            "JWT_ISSUER": os.environ.get("JWT_ISSUER"),
            "JWT_AUDIENCE": os.environ.get("JWT_AUDIENCE"),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeError("Missing authentication settings: " + ", ".join(missing))
        try:
            leeway_seconds = int(os.environ.get("JWT_LEEWAY_SECONDS", "0"))
        except ValueError as error:
            raise RuntimeError("JWT_LEEWAY_SECONDS must be an integer") from error
        return cls(
            required["JWT_JWKS_URL"],
            required["JWT_ISSUER"],
            required["JWT_AUDIENCE"],
            tenant_claim=os.environ.get("JWT_TENANT_CLAIM", "tid"),
            groups_claim=os.environ.get("JWT_GROUPS_CLAIM", "groups"),
            leeway_seconds=leeway_seconds,
        )

    def resolve(self, request: Any) -> AuthenticatedPrincipal:
        token = _bearer_token(request)
        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                leeway=self.leeway_seconds,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except Exception:
            raise AuthenticationError("Bearer token validation failed") from None

        return _principal_from_claims(request, claims, self.tenant_claim, self.groups_claim)


class StaticRS256IdentityProvider:
    def __init__(
        self,
        public_key_pem: str,
        issuer: str,
        audience: str,
        *,
        tenant_claim: str = "tid",
        groups_claim: str = "groups",
        leeway_seconds: int = 0,
        key_id: str | None = None,
    ):
        try:
            public_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        except (TypeError, ValueError) as error:
            raise ValueError("JWT public key must be a valid PEM key") from error
        if not isinstance(public_key, RSAPublicKey):
            raise ValueError("JWT public key must be RSA")
        if not issuer.strip() or not audience.strip():
            raise ValueError("JWT issuer and audience must be configured")
        if not tenant_claim.strip() or not groups_claim.strip():
            raise ValueError("JWT tenant and groups claim names must be non-empty")
        if not 0 <= leeway_seconds <= 60:
            raise ValueError("JWT leeway must be between 0 and 60 seconds")
        self.public_key = public_key
        self.issuer = issuer
        self.audience = audience
        self.tenant_claim = tenant_claim
        self.groups_claim = groups_claim
        self.leeway_seconds = leeway_seconds
        self.key_id = key_id

    def resolve(self, request: Any) -> AuthenticatedPrincipal:
        token = _bearer_token(request)
        try:
            if self.key_id:
                header = jwt.get_unverified_header(token)
                if header.get("kid") != self.key_id:
                    raise AuthenticationError("Bearer token uses an unknown signing key")
            claims = jwt.decode(
                token,
                self.public_key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                leeway=self.leeway_seconds,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except AuthenticationError:
            raise
        except Exception:
            raise AuthenticationError("Bearer token validation failed") from None

        return _principal_from_claims(request, claims, self.tenant_claim, self.groups_claim)