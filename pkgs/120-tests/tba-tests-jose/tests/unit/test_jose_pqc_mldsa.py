from __future__ import annotations

import asyncio
import base64
import json
import os
import stat

import pytest

from tba_auth import load_pqc_public_jwk, load_pqc_signing_jwk, sign_jws, verify_jws
from tba_auth.jwtoken import JWTCoder
from tba_auth.runtime_cfg import settings as facade_settings
from tba_protocol_oauth.standards._rfc9700.sender_constraints import discovery_policy_metadata
from tba_provider_identity_jose import key_management
from tba_provider_identity_jose.pqc import (
    ML_DSA_65_ALG,
    PQC_REQUIRED_DEPENDENCY,
    generate_pqc_signature_keypair,
    pqc_backend_report,
    pqc_public_jwk,
    pqc_signing_jwk,
    sign_pqc_payload,
    verify_pqc_signature,
)
from tba_runtime_identity.deployment import resolve_deployment
from tba_runtime_identity.settings import settings as runtime_settings


def _jwt_header(token: str) -> dict[str, object]:
    header_segment = token.split(".")[0]
    padded = header_segment + "=" * (-len(header_segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))


def test_pqc_signature_round_trip_uses_required_backend() -> None:
    report = pqc_backend_report()
    assert report["library"] == "pqcrypto"
    assert report["required_dependency"] == PQC_REQUIRED_DEPENDENCY
    assert report["available"] is True

    keypair = generate_pqc_signature_keypair()
    payload = b"tba-auth-pqc-runtime"
    signature = sign_pqc_payload(payload, keypair.secret_key)

    assert keypair.algorithm == ML_DSA_65_ALG
    assert verify_pqc_signature(payload, signature, keypair.public_key)
    assert not verify_pqc_signature(b"tampered", signature, keypair.public_key)


@pytest.mark.parametrize("algorithm", ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87"])
def test_compact_jws_uses_ml_dsa_signature(algorithm: str) -> None:
    keypair = generate_pqc_signature_keypair(algorithm=algorithm)
    signing_jwk = pqc_signing_jwk(
        keypair.secret_key, keypair.public_key, kid="pqc-jws-test", algorithm=algorithm
    )
    public_jwk = pqc_public_jwk(keypair.public_key, kid="pqc-jws-test", algorithm=algorithm)

    token = asyncio.run(sign_jws("payload", signing_jwk, alg=algorithm))

    assert _jwt_header(token)["alg"] == algorithm
    assert asyncio.run(verify_jws(token, public_jwk)) == "payload"

    tampered = token.rsplit(".", 1)[0] + ".AA"
    with pytest.raises(RuntimeError, match="invalid JWS signature"):
        asyncio.run(verify_jws(tampered, public_jwk))


def test_pqc_key_management_persists_signing_jwk_and_exports_public_jwk(tmp_path) -> None:
    key_path = tmp_path / "keys" / "jwt_ml_dsa_65.json"

    created = key_management.generate_pqc_jwt_keypair(path=key_path)
    signing_jwk = key_management.load_pqc_signing_jwk(path=key_path)
    public_jwk = key_management.load_pqc_public_jwk(path=key_path)

    assert key_path.is_file()
    if os.name == "posix":
        assert stat.S_IMODE(key_path.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    assert signing_jwk["kid"] == created["kid"]
    assert signing_jwk["alg"] == ML_DSA_65_ALG
    assert "d" in signing_jwk
    assert public_jwk["kid"] == signing_jwk["kid"]
    assert public_jwk["x"] == signing_jwk["x"]
    assert "d" not in public_jwk


def test_pqc_key_management_rejects_insecure_private_key_permissions(tmp_path) -> None:
    key_path = tmp_path / "keys" / "jwt_ml_dsa_65.json"
    key_management.generate_pqc_jwt_keypair(path=key_path)
    if os.name == "nt":
        # A normally created file inherits the parent DACL.
        key_path.unlink()
        key_path.write_text("{}", encoding="utf-8")
    else:
        os.chmod(key_path, 0o644)

    with pytest.raises(PermissionError, match="must have (mode 0600|an owner-only DACL)"):
        key_management.load_pqc_signing_jwk(path=key_path)


def test_pqc_key_management_rejects_private_key_symlinks(tmp_path) -> None:
    key_path = tmp_path / "keys" / "jwt_ml_dsa_65.json"
    alias_path = tmp_path / "keys" / "jwt_ml_dsa_65.alias.json"
    key_management.generate_pqc_jwt_keypair(path=key_path)
    try:
        alias_path.symlink_to(key_path)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Creating Windows symlinks requires developer mode or privilege")
        raise

    with pytest.raises(PermissionError, match="must not be a symbolic link"):
        key_management.load_pqc_signing_jwk(path=alias_path)


def test_top_level_pqc_jwk_exports_share_runtime_key(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(key_management, "_DEFAULT_PQC_KEY_PATH", tmp_path / "jwt_ml_dsa_65.json")

    signing_jwk = load_pqc_signing_jwk()
    public_jwk = load_pqc_public_jwk()

    assert signing_jwk["alg"] == ML_DSA_65_ALG
    assert public_jwk["x"] == signing_jwk["x"]
    assert "d" not in public_jwk


def test_jwt_coder_signs_and_verifies_ml_dsa_65_when_configured(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(key_management, "_DEFAULT_PQC_KEY_PATH", tmp_path / "jwt_ml_dsa_65.json")
    monkeypatch.setattr(facade_settings, "jwt_signing_alg", ML_DSA_65_ALG)
    monkeypatch.setattr(facade_settings, "enable_pqc_jose", True)

    coder = JWTCoder.default()
    token = coder.sign(
        sub="subject-1",
        tid="tenant-1",
        issuer="https://issuer.example",
        audience="https://api.example",
    )

    assert _jwt_header(token)["alg"] == ML_DSA_65_ALG
    payload = coder.decode(
        token,
        issuer="https://issuer.example",
        audience="https://api.example",
        verify_revocation=False,
    )
    assert payload["sub"] == "subject-1"
    assert payload["tid"] == "tenant-1"
    assert payload["iss"] == "https://issuer.example"
    assert payload["aud"] == "https://api.example"


def test_oauth_metadata_advertises_ml_dsa_when_pqc_profile_enabled(monkeypatch) -> None:
    monkeypatch.setattr(runtime_settings, "enable_pqc_jose", True)
    monkeypatch.setattr(runtime_settings, "jwt_signing_alg", ML_DSA_65_ALG)
    monkeypatch.setattr(runtime_settings, "enable_rfc9068", True)

    metadata = discovery_policy_metadata(resolve_deployment(runtime_settings, profile="production"))

    assert ML_DSA_65_ALG in metadata["access_token_signing_alg_values_supported"]

def test_pqc_jwks_publication_interoperates_with_cryptography(monkeypatch, tmp_path) -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey, MLDSA65PublicKey
    from tba_provider_identity_jose import jwks_publication
    from tba_provider_security_signing_pqc import PQCError, b64url, public_key_from_pqc_jwk

    private_path = tmp_path / "signing.json"
    key_management.generate_pqc_jwt_keypair(path=private_path)
    signing_key = key_management.load_pqc_signing_jwk(path=private_path)
    config = SimpleNamespace(jwt_signing_alg="EdDSA", enable_pqc_jose=False)
    monkeypatch.setattr(jwks_publication, "settings", config)
    monkeypatch.setattr(jwks_publication, "ensure_rsa_jwt_key", AsyncMock())
    monkeypatch.setattr(jwks_publication, "ensure_ed25519_key", AsyncMock())
    monkeypatch.setattr(jwks_publication, "rotation_jwks_cache", lambda: ())
    monkeypatch.setattr(
        jwks_publication, "rsa_key_provider",
        lambda: SimpleNamespace(jwks=AsyncMock(return_value={"keys": [{"kid": "rsa", "kty": "RSA"}]})),
    )
    monkeypatch.setattr(
        jwks_publication, "ed25519_provider",
        lambda: SimpleNamespace(jwks=AsyncMock(return_value={"keys": [{"kid": "ed", "kty": "OKP"}]})),
    )
    monkeypatch.setattr(
        jwks_publication, "load_pqc_public_jwk",
        lambda: key_management.load_pqc_public_jwk(path=private_path),
    )

    before = asyncio.run(jwks_publication.build_combined_jwks_document())
    assert {key["kid"] for key in before["keys"]} == {"rsa", "ed"}
    config.enable_pqc_jose = True
    document = asyncio.run(jwks_publication.build_combined_jwks_document())
    akp = next(key for key in document["keys"] if key["kty"] == "AKP")
    assert set(akp) == {"kty", "alg", "use", "kid", "pub"}
    assert akp["kid"] == signing_key["kid"]
    assert akp["pub"] == signing_key["x"]
    with pytest.raises(PQCError):
        public_key_from_pqc_jwk({**akp, "priv": "should-not-be-public"})
    with pytest.raises(PQCError):
        public_key_from_pqc_jwk({**akp, "pub": "AA"})

    token = asyncio.run(sign_jws('{"sub":"tba-pilot"}', signing_key, alg=ML_DSA_65_ALG))
    signing_input, signature = token.rsplit(".", 1)
    public_key = MLDSA65PublicKey.from_public_bytes(base64.urlsafe_b64decode(akp["pub"] + "=="))
    public_key.verify(base64.urlsafe_b64decode(signature + "=="), signing_input.encode("ascii"))
    assert asyncio.run(verify_jws(token, akp)) == '{"sub":"tba-pilot"}'
    with pytest.raises(RuntimeError, match="key identifier mismatch"):
        asyncio.run(verify_jws(token, {**akp, "kid": "another-key"}))

    peer_key = MLDSA65PrivateKey.generate()
    peer_jwk = {**akp, "pub": b64url(peer_key.public_key().public_bytes_raw())}
    peer_sig = b64url(peer_key.sign(signing_input.encode("ascii")))
    assert asyncio.run(verify_jws(f"{signing_input}.{peer_sig}", peer_jwk)) == '{"sub":"tba-pilot"}'
