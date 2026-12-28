"""Exercise deployable WIT issuance and delegated, replay-consuming WPT checks."""


import pytest
from tigrbl import TigrblApp

from tba_app_backend_wit_issuance import WitIssuerConfig, build_app as build_issuer
from tba_concrete_jwt import decode_jwt_unverified
from tba_contracts_proof_of_possession import (
    ConfirmationKeyBinding,
    PossessionProofContext,
    PossessionProofIssuerPort,
    PossessionProofVerificationRequest,
)
from tba_profile_workload_proof_wimse_wpt import (
    WptProofIssuer,
    WptProofVerifier,
    issue_wpt,
    present_wit,
)
from tba_provider_replay_memory import MemoryReplayCheckProvider
from tba_router_wpt_verification import build_wpt_verification_router
from tba_runtime_identity.composition.workload_identity import (
    WorkloadIdentityRuntimeConfig,
    build_workload_identity_composition,
)

from tba_tests_workload_credential_conformance.service_fixtures import (
    AUDIENCE,
    NOW,
    SUBJECT,
    RecordingReplayStore,
    authenticate,
    authorize,
    client,
    digest,
    material as material,
    proof_body,
    remote_app,
)


def test_carrier_neutral_issuer_round_trips_through_contract(material):
    signer, wit, confirmation, trust = material
    issuer: PossessionProofIssuerPort = WptProofIssuer(
        signer, wit, workload_key_reference="workload", clock=lambda: NOW
    )
    context = PossessionProofContext(
        audience=AUDIENCE,
        accompanying_token_digests={"txn-token": digest("transaction")},
    )
    proof = issuer.issue(context)
    other = issuer.issue(context)
    assert proof.proof_id != other.proof_id
    assert proof.context.credential_digest == digest(wit)
    assert proof.expires_at.timestamp() == NOW + 60
    claims = decode_jwt_unverified(proof.artifact).claims
    assert claims["tth"] == digest("transaction")
    verifier = WptProofVerifier(
        trust_by_domain=trust,
        replay_store=MemoryReplayCheckProvider(),
        clock=lambda: NOW,
    )
    request = PossessionProofVerificationRequest(
        proof, ConfirmationKeyBinding("jwk", confirmation), proof.context
    )
    assert verifier.verify(request).valid
    assert not verifier.verify(request).valid


@pytest.mark.parametrize(
    "context",
    [
        PossessionProofContext(),
        PossessionProofContext(audience=AUDIENCE, credential_digest="wrong"),
        PossessionProofContext(audience=AUDIENCE, target_uri=AUDIENCE + "/other"),
        PossessionProofContext(audience=AUDIENCE, method="POST"),
    ],
)
def test_issuer_rejects_unfulfilled_context_bindings(material, context):
    with pytest.raises(ValueError):
        WptProofIssuer(
            material[0], material[1], workload_key_reference="workload"
        ).issue(context)


@pytest.mark.parametrize("lifetime", [0, -1, 301, True, 1.5])
def test_issuer_rejects_invalid_lifetimes(material, lifetime):
    with pytest.raises(ValueError, match="lifetime"):
        WptProofIssuer(
            material[0],
            material[1],
            workload_key_reference="workload",
            lifetime_seconds=lifetime,
        )


def test_issue_wpt_caps_expiry_and_rejects_expired_wit_and_wrong_key(material):
    signer, wit, _, _ = material
    proof = issue_wpt(
        signer, wit, workload_key_reference="workload", audience=AUDIENCE, now=NOW + 890
    )
    assert decode_jwt_unverified(proof).claims["exp"] == NOW + 900
    with pytest.raises(ValueError, match="expired"):
        issue_wpt(
            signer,
            wit,
            workload_key_reference="workload",
            audience=AUDIENCE,
            now=NOW + 900,
        )
    with pytest.raises(ValueError, match="expired"):
        present_wit(
            signer,
            wit,
            workload_key_reference="workload",
            target_uri=AUDIENCE,
            now=NOW + 900,
        )
    with pytest.raises(ValueError):
        issue_wpt(
            signer, wit, workload_key_reference="issuer", audience=AUDIENCE, now=NOW
        )


def test_http_presentation_keeps_transaction_binding(material):
    signer, wit, _, _ = material
    headers = present_wit(
        signer,
        wit,
        workload_key_reference="workload",
        target_uri=AUDIENCE + "?q=1#part",
        now=NOW,
        transaction_token="transaction",
    )
    claims = decode_jwt_unverified(headers["Authorization"].split()[1]).claims
    assert claims["aud"] == AUDIENCE
    assert claims["tth"] == digest(headers["Txn-Token"])


@pytest.mark.parametrize(
    "bindings",
    [{"Txn-Token": "x" * 43}, {"txn-token": "bad"}, {"authorization": "x" * 43}],
)
def test_issue_wpt_rejects_invalid_digest_inputs(material, bindings):
    with pytest.raises(ValueError, match="digest"):
        proof_body(material, accompanying_token_digests=bindings)


@pytest.mark.asyncio
async def test_wit_backend_enforces_enrollment_and_key_authorization(material):
    signer, _, confirmation, trust = material

    async def resolve(principal):
        return SUBJECT if principal == "recipient" else None

    async def authorize_key(principal, proposed):
        return principal == "recipient" and proposed == confirmation

    app = build_issuer(
        WitIssuerConfig(
            "example.org", "https://issuer.example.org", "issuer", "issuer", "EdDSA"
        ),
        signer=signer,
        authenticate=authenticate,
        resolve_identity=resolve,
        authorize_confirmation_key=authorize_key,
        clock=lambda: NOW,
    )
    async with client(app) as http:
        payload = {"confirmation_jwk": confirmation}
        assert (await http.post("/wit/issue", json=payload)).status_code == 401
        assert (
            await http.post(
                "/wit/issue", json=payload, headers={"Authorization": "Bearer outsider"}
            )
        ).status_code == 403
        denied = await http.post(
            "/wit/issue",
            json={"confirmation_jwk": trust["example.org"][0]},
            headers={"Authorization": "Bearer recipient"},
        )
        assert denied.status_code == 403
        issued = await http.post(
            "/wit/issue", json=payload, headers={"Authorization": "Bearer recipient"}
        )
    assert issued.status_code == 200, issued.text
    assert issued.headers["cache-control"] == "no-store"
    wit = issued.json()["workload_identity_token"]
    body = proof_body((signer, wit, confirmation, trust))
    async with client(remote_app(material, RecordingReplayStore())) as http:
        accepted = await http.post(
            "/wpt/verify", json=body, headers={"Authorization": "Bearer recipient"}
        )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["subject"] == SUBJECT


@pytest.mark.asyncio
async def test_router_mounts_independently(material):
    app = TigrblApp()
    app.include_router(
        build_wpt_verification_router(
            verifier=WptProofVerifier(
                trust_by_domain=material[3],
                replay_store=RecordingReplayStore(),
                clock=lambda: NOW,
            ),
            audience=AUDIENCE,
            authenticate=authenticate,
            authorize_verification=authorize,
        )
    )
    async with client(app) as http:
        response = await http.post(
            "/wpt/verify",
            json=proof_body(material),
            headers={"Authorization": "Bearer recipient"},
        )
    assert response.status_code == 200


def test_runtime_wires_optional_issuer_and_rejects_partial_configuration(material):
    dependencies = {
        "credential_provider": object(),
        "credential_verifier": object(),
        "wit_trust_by_domain": material[3],
        "wpt_replay_store": RecordingReplayStore(),
        "wpt_signer": material[0],
        "wpt_wit": material[1],
        "wpt_workload_key_reference": "workload",
    }
    config = WorkloadIdentityRuntimeConfig(enable_wimse_wit=True, enable_wimse_wpt=True)
    composition = build_workload_identity_composition(config, dependencies=dependencies)
    assert isinstance(composition.dependencies["wimse_wpt_issuer"], WptProofIssuer)
    dependencies.pop("wpt_wit")
    with pytest.raises(ValueError, match="missing WPT issuer"):
        build_workload_identity_composition(config, dependencies=dependencies)
