"""Authenticate locally provisioned users with bearer digests or signed access tokens."""

import hashlib
import hmac
import os
import time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field, StringConstraints, TypeAdapter

from enterprise_agent.llm import Contract


Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
bearer = HTTPBearer(auto_error=False)


class Identity(Contract):
    subject: Name
    department: Name
    role: Literal["employee", "support", "admin"]
    token_sha256: Digest | None = Field(default=None, repr=False)
    oidc_sub: str | None = Field(default=None, min_length=1, max_length=255)
    expires_at: int


def identities() -> list[Identity]:
    values = TypeAdapter(list[Identity]).validate_json(os.getenv("SERVICE_IDENTITIES", "[]"))
    for key in ("subject", "token_sha256", "oidc_sub"):
        entries = [getattr(x, key) for x in values if getattr(x, key) is not None]
        if len(entries) != len(set(entries)):
            raise ValueError("Service identities must have unique subjects and credentials.")
    if any(x.token_sha256 is None and x.oidc_sub is None for x in values):
        raise ValueError("Every identity needs a bearer digest or an OIDC subject.")
    return values


class AccessTokens:
    """Validate issuer-pinned RS256 JWT access tokens against a locally supplied public key."""

    def __init__(self):
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
        self.key = load_pem_public_key(Path(os.environ["SERVICE_OIDC_PUBLIC_KEY"]).read_bytes())
        if not isinstance(self.key, RSAPublicKey) or self.key.key_size < 2048:
            raise ValueError("An RSA public key of at least 2048 bits is required.")
        self.issuer = os.environ["SERVICE_OIDC_ISSUER"]
        self.audience = os.environ["SERVICE_OIDC_AUDIENCE"]
        if not self.issuer.startswith("https://") or not self.audience:
            raise ValueError("Configure an HTTPS issuer and an API audience.")

    def subject(self, token):
        import jwt
        try:
            if jwt.get_unverified_header(token).get("typ", "").lower() != "at+jwt":
                return None
            claims = jwt.decode(token, self.key, algorithms=["RS256"], issuer=self.issuer,
                                audience=self.audience, options={"require": ["exp", "iat", "iss", "aud", "sub"]})
            return claims["sub"]
        except (jwt.InvalidTokenError, AttributeError):
            return None


def authenticate(request: Request, credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Identity:
    if credential and len(credential.credentials) <= 8192:
        digest = hashlib.sha256(credential.credentials.encode()).hexdigest()
        oidc_sub = None
        if request.app.state.oidc and credential.credentials.count(".") == 2:
            oidc_sub = request.app.state.oidc.subject(credential.credentials)
        for identity in request.app.state.identities:
            local = identity.token_sha256 and hmac.compare_digest(identity.token_sha256, digest)
            if (local or (oidc_sub is not None and identity.oidc_sub == oidc_sub)) and identity.expires_at > time.time():
                return identity
    raise HTTPException(401, "A valid service token is required.", headers={"WWW-Authenticate": "Bearer"})


def monitor(request: Request, credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    expected = os.getenv("SERVICE_METRICS_SHA256")
    if credential and expected and len(credential.credentials) <= 1024:
        actual = hashlib.sha256(credential.credentials.encode()).hexdigest()
        if hmac.compare_digest(actual, expected):
            return
    if authenticate(request, credential).role != "admin":
        raise HTTPException(403, "Metrics permission required.")


Actor = Annotated[Identity, Depends(authenticate)]


def require_support(actor: Identity) -> None:
    if actor.role == "employee":
        raise HTTPException(403, "Support or admin permission required.")
