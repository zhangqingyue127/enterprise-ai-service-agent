import time

import pytest


def test_signed_access_token_scope_and_expiry(tmp_path, monkeypatch):
    jwt = pytest.importorskip("jwt")
    pytest.importorskip("fastapi")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from enterprise_agent.service_auth import AccessTokens

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    path = tmp_path / "public.pem"
    path.write_bytes(pem)
    monkeypatch.setenv("SERVICE_OIDC_PUBLIC_KEY", str(path))
    monkeypatch.setenv("SERVICE_OIDC_ISSUER", "https://issuer.example")
    monkeypatch.setenv("SERVICE_OIDC_AUDIENCE", "service-api")
    validator = AccessTokens()
    now = int(time.time())
    claims = dict(iss="https://issuer.example", aud="service-api", exp=now + 300, iat=now, sub="staff-36")
    def sign(payload, typ="at+jwt"):
        return jwt.encode(payload, key, algorithm="RS256", headers={"typ": typ})
    assert validator.subject(sign(claims)) == "staff-36"
    assert validator.subject(sign(claims, "JWT")) is None
    assert validator.subject(sign(dict(claims, aud="different"))) is None
    assert validator.subject(sign(dict(claims, exp=now-1))) is None
    assert validator.subject(sign(dict(claims, iss="https://different.example"))) is None
