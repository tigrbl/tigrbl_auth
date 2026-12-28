"""Workload token, proof, replay and verifier service fixtures."""

from hashlib import sha256

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from httpx import ASGITransport, AsyncClient
import pytest

from tba_app_backend_wpt_verifier import (
    WptVerifierSettings,
    build_app as build_verifier,
)
from tba_primitives_identity import base64url_encode
from tba_profile_workload_credential_wimse_wit import issue_wit
from tba_profile_workload_proof_wimse_wpt import (
    issue_wpt,
)
from tba_provider_jose_cryptography import JwsCryptographyProvider
from tba_provider_replay_memory import MemoryReplayCheckProvider

NOW = 1_800_000_000
AUDIENCE = "https://resource.example.org/work"
SUBJECT = "wimse://example.org/workload"


def digest(value):
    return base64url_encode(sha256(value.encode("ascii")).digest())


def jwk(key):
    return {
        "kty": "OKP",
        "crv": "Ed25519",
        "alg": "EdDSA",
        "x": base64url_encode(
            key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        ),
    }


class RecordingReplayStore:
    def __init__(self):
        self.calls = 0
        self.store = MemoryReplayCheckProvider()

    def check_and_store(self, key, *, now, ttl_s):
        self.calls += 1
        return self.store.check_and_store(key, now=now, ttl_s=ttl_s)


@pytest.fixture
def material():
    issuer = Ed25519PrivateKey.generate()
    workload = Ed25519PrivateKey.generate()
    signer = JwsCryptographyProvider({"issuer": issuer, "workload": workload})
    confirmation = jwk(workload)
    wit = issue_wit(
        signer,
        subject=SUBJECT,
        confirmation_jwk=confirmation,
        issuer_key_reference="issuer",
        issuer_key_id="issuer",
        issuer_algorithm="EdDSA",
        issued_at=NOW,
        expires_at=NOW + 900,
        issuer="https://issuer.example.org",
    )
    return (
        signer,
        wit,
        confirmation,
        {"example.org": [{**jwk(issuer), "kid": "issuer"}]},
    )


def proof_body(material, **options):
    signer, wit, _, _ = material
    return {
        "workload_identity_token": wit,
        "workload_proof_token": issue_wpt(
            signer,
            wit,
            workload_key_reference="workload",
            audience=AUDIENCE,
            now=NOW,
            **options,
        ),
    }


async def authenticate(request):
    return {"Bearer recipient": "recipient", "Bearer outsider": "outsider"}.get(
        request.headers.get("authorization")
    )


async def authorize(principal):
    return principal == "recipient"


def remote_app(material, store, *, required=()):
    return build_verifier(
        WptVerifierSettings(AUDIENCE, material[3], required_token_headers=required),
        replay_store=store,
        authenticate=authenticate,
        authorize_verification=authorize,
        clock=lambda: NOW,
    )


def client(app):
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="https://verifier.example.org"
    )
