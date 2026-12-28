"""Exercise deployable WIT issuance and delegated, replay-consuming WPT checks."""

import asyncio
from copy import deepcopy

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest

from tba_app_backend_wpt_verifier import (
    WptVerifierSettings,
    build_app as build_verifier,
)
from tba_concrete_jwt import decode_jwt_unverified
from tba_profile_workload_proof_wimse_wpt import (
    WptProofVerifier,
)
from tba_provider_jose_cryptography.jws import sign_compact_jwt

from tba_tests_workload_credential_conformance.service_fixtures import (
    AUDIENCE,
    NOW,
    SUBJECT,
    RecordingReplayStore,
    authenticate,
    authorize,
    client,
    digest,
    jwk,
    material as material,
    proof_body,
    remote_app,
)


@pytest.mark.asyncio
async def test_remote_verification_authenticates_caller_before_consuming_proof(
    material,
):
    store = RecordingReplayStore()
    body = proof_body(material)
    async with client(remote_app(material, store)) as http:
        assert (await http.post("/wpt/verify", json=body)).status_code == 401
        assert (
            await http.post(
                "/wpt/verify", json=body, headers={"Authorization": "Bearer outsider"}
            )
        ).status_code == 403
        assert store.calls == 0
        accepted = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
        replayed = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {
        "valid": True,
        "subject": SUBJECT,
        "audience": AUDIENCE,
        "proof_id": decode_jwt_unverified(body["workload_proof_token"]).claims["jti"],
        "expires_at": NOW + 60,
    }
    assert replayed.status_code == 401
    assert store.calls == 2  # Exactly one check per authorized verification attempt.
    assert (
        accepted.headers["cache-control"]
        == replayed.headers["cache-control"]
        == "no-store"
    )
    assert body["workload_proof_token"] not in accepted.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutation",
    ["audience", "proof_signature", "wit_signature", "expiry", "wit_binding"],
)
async def test_remote_rejects_invalid_proofs_without_consuming_replay(
    material, mutation
):
    body = proof_body(material)
    signer = material[0]
    if mutation in {"proof_signature", "wit_signature"}:
        field = (
            "workload_proof_token"
            if mutation == "proof_signature"
            else "workload_identity_token"
        )
        parts = body[field].split(".")
        parts[2] = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
        body[field] = ".".join(parts)
    else:
        claims = dict(decode_jwt_unverified(body["workload_proof_token"]).claims)
        claims.update(
            {"aud": AUDIENCE + "/other"}
            if mutation == "audience"
            else {"exp": NOW}
            if mutation == "expiry"
            else {"wth": digest("different-wit")}
        )
        body["workload_proof_token"] = sign_compact_jwt(
            signer,
            claims,
            headers={"typ": "wpt+jwt", "alg": "EdDSA"},
            key_reference="workload",
        )
    store = RecordingReplayStore()
    async with client(remote_app(material, store)) as http:
        rejected = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
    assert rejected.status_code == 401, rejected.text
    assert store.calls == 0


@pytest.mark.asyncio
async def test_remote_trust_is_configured_and_not_taken_from_submission(material):
    store = RecordingReplayStore()
    wrong = deepcopy(material[3])
    wrong["example.org"][0].update(jwk(Ed25519PrivateKey.generate()))
    app = build_verifier(
        WptVerifierSettings(AUDIENCE, wrong),
        replay_store=store,
        authenticate=authenticate,
        authorize_verification=authorize,
        clock=lambda: NOW,
    )
    async with client(app) as http:
        response = await http.post(
            "/wpt/verify",
            json=proof_body(material),
            headers={"Authorization": "Bearer recipient"},
        )
    assert response.status_code == 401
    assert store.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("malformed", ["not-a-jwt", "a.b.c", "é", ".", ".."])
@pytest.mark.parametrize("field", ["workload_identity_token", "workload_proof_token"])
async def test_remote_rejects_malformed_token_encodings(material, malformed, field):
    body = {**proof_body(material), field: malformed}
    store = RecordingReplayStore()
    async with client(remote_app(material, store)) as http:
        response = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
    assert response.status_code == 401
    assert store.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad",
    [
        {"audience": "https://attacker.example.org"},
        {"trust_by_domain": {}},
        {"token_headers": [{"name": "Authorization", "value": "replacement"}]},
        {"token_headers": [{"name": "Txn-Token", "value": "bad\nheader"}]},
        {"workload_proof_token": "x" * 16385},
    ],
)
async def test_remote_rejects_caller_policy_overrides_and_malformed_input(
    material, bad
):
    store = RecordingReplayStore()
    async with client(remote_app(material, store)) as http:
        response = await http.post(
            "/wpt/verify",
            json={**proof_body(material), **bad},
            headers={"Authorization": "Bearer recipient"},
        )
        malformed = await http.post(
            "/wpt/verify", content=b"{", headers={"Authorization": "Bearer recipient"}
        )
    assert response.status_code == malformed.status_code == 400
    assert store.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("supplied", ["missing", "substituted", "duplicate", "correct"])
async def test_remote_requires_exact_transaction_and_other_token_bindings(
    material, supplied
):
    body = proof_body(
        material,
        accompanying_token_digests={
            "txn-token": digest("transaction"),
            "x-access-token": digest("access"),
        },
    )
    headers = [
        {"name": "Txn-Token", "value": "transaction"},
        {"name": "X-Access-Token", "value": "access"},
    ]
    if supplied == "missing":
        headers.pop()
    elif supplied == "substituted":
        headers[0]["value"] = "replacement"
    elif supplied == "duplicate":
        headers.append(dict(headers[0]))
    body["token_headers"] = headers
    store = RecordingReplayStore()
    async with client(
        remote_app(material, store, required=("txn-token", "x-access-token"))
    ) as http:
        response = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
    assert response.status_code == (200 if supplied == "correct" else 401), (
        response.text
    )
    assert store.calls == (1 if supplied == "correct" else 0)


@pytest.mark.asyncio
async def test_required_binding_cannot_be_omitted_from_both_proof_and_request(material):
    async with client(
        remote_app(material, RecordingReplayStore(), required=("x-access-token",))
    ) as http:
        response = await http.post(
            "/wpt/verify",
            json=proof_body(material),
            headers={"Authorization": "Bearer recipient"},
        )
    assert response.status_code == 401


@pytest.mark.parametrize(
    "present,signed,duplicate,accepted",
    [
        (False, False, False, True),
        (True, True, False, True),
        (True, False, False, False),
        (False, True, False, False),
        (True, True, True, False),
    ],
)
def test_optional_binding_headers_preserve_existing_receiver_contract(
    material, present, signed, duplicate, accepted
):
    body = proof_body(
        material,
        accompanying_token_digests={"x-context": digest("context")} if signed else {},
    )
    headers = [
        ("Workload-Identity-Token", body["workload_identity_token"]),
        ("Authorization", "WPT " + body["workload_proof_token"]),
    ]
    if present:
        headers.append(("X-Context", "context"))
    if duplicate:
        headers.append(("x-context", "context"))
    store = RecordingReplayStore()
    verifier = WptProofVerifier(
        trust_by_domain=material[3], replay_store=store, clock=lambda: NOW
    )
    if accepted:
        assert (
            verifier.authenticate_request(
                headers, audience=AUDIENCE, bound_token_headers=("X-Context",)
            ).claims["sub"]
            == SUBJECT
        )
        assert store.calls == 1
    else:
        with pytest.raises(ValueError, match="binding"):
            verifier.authenticate_request(
                headers, audience=AUDIENCE, bound_token_headers=("X-Context",)
            )
        assert store.calls == 0


@pytest.mark.asyncio
async def test_two_verifier_instances_share_atomic_replay_state(material):
    store = RecordingReplayStore()
    body = proof_body(material)
    async with (
        client(remote_app(material, store)) as left,
        client(remote_app(material, store)) as right,
    ):
        results = await asyncio.gather(
            *[
                http.post(
                    "/wpt/verify",
                    json=body,
                    headers={"Authorization": "Bearer recipient"},
                )
                for http in (left, right)
            ]
        )
    assert sorted(result.status_code for result in results) == [200, 401]
