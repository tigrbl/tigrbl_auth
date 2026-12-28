import asyncio
from datetime import datetime, timezone

import pytest

from tba_capability_attestation_appraisal import AttestationAppraisalCapability
from tba_capability_digital_credential_issuance import DigitalCredentialIssuanceCapability
from tba_capability_digital_credential_presentation import (
    DigitalCredentialPresentationCapability,
)
from tba_contracts_identity.attestation import (
    AppraisalResult,
    AttestationEvidence,
    EvidenceVerificationResult,
    VerifiedAttestationEvidence,
)
from tba_contracts_identity.tokens import (
    ProtectedTokenEnvelope,
    TokenEnvelopeFormat,
    TokenProfile,
    VerifiedTokenEnvelope,
)
from tba_contracts_identity.digital_credentials import (
    CredentialConfiguration,
    CredentialFormat,
    CredentialIssuanceRequest,
    CredentialIssuanceResult,
    CredentialType,
    DigitalCredential,
    PresentationRequest,
    PresentationResult,
    TransactionBinding,
)
from tba_contracts_identity.security_events import (
    SecurityEvent,
    SecurityEventSubscription,
)
from tba_contracts_workload_identity import (
    WorkloadCredential, WorkloadCredentialRequest, WorkloadCredentialSet,
    WorkloadIdentityRef, WorkloadReference,
)
from tba_primitives_identity import CredentialFormat as WorkloadFormat, WorkloadCredentialId, WorkloadReferenceId
from tba_capability_security_event_delivery import SecurityEventsCapability
from tba_capability_workload_identity import WorkloadIdentityCapability


class _Issuer:
    def issue(self, request):
        return CredentialIssuanceResult(DigitalCredential(request.format, "encoded"))


class _WalletVerifier:
    def verify_wallet_attestation(self, value):
        return value == "valid-wallet"


def test_issuance_capability_composes_configuration_wallet_policy_and_issuer():
    format_ = CredentialFormat("dc+sd-jwt")
    configuration = CredentialConfiguration(
        "employee", CredentialType("urn:employee", format_), (format_,)
    )
    configurations = {}
    offers = []
    issuances = []
    capability = DigitalCredentialIssuanceCapability(
        _Issuer(),
        lambda value: configurations.__setitem__(value.identifier, value),
        configurations.get,
        offers.append,
        lambda request, result: issuances.append((request, result)),
        _WalletVerifier(),
    )
    asyncio.run(capability.register_configuration(configuration))
    assert asyncio.run(
        capability.offer("https://issuer", ("employee",))
    ).configuration_ids == (
        "employee",
    )
    result = asyncio.run(
        capability.issue(
            CredentialIssuanceRequest("employee", format_),
            wallet_attestation="valid-wallet",
            require_wallet_attestation=True,
        )
    )
    assert result.credential is not None
    assert offers and issuances


class _PresentationVerifier:
    def verify(self, value, request):
        return PresentationResult(value == "valid")


def test_presentation_capability_enforces_consent_and_replay_before_verification():
    consumed = set()
    transactions = []
    results = []
    capability = DigitalCredentialPresentationCapability(
        _PresentationVerifier(),
        lambda audience, key: (
            (audience, key) not in consumed and not consumed.add((audience, key))
        ),
        lambda holder, request: holder == "alice",
        lambda holder, request: transactions.append((holder, request)),
        lambda holder, request, result: results.append((holder, request, result)),
    )
    request = PresentationRequest(
        ("dc+sd-jwt",), TransactionBinding("nonce", "https://verifier")
    )
    assert asyncio.run(capability.present("alice", "valid", request)).valid
    assert not asyncio.run(capability.present("alice", "valid", request)).valid
    assert len(transactions) == 2
    assert len(results) == 2


class _Appraiser:
    def appraise(self, evidence):
        return AppraisalResult(True, "approved")


class _EvidenceVerifier:
    def verify_evidence(self, evidence):
        envelope = ProtectedTokenEnvelope(
            evidence.raw or "verified-token",
            TokenEnvelopeFormat.JWT,
            TokenProfile.ENTITY_ATTESTATION_TOKEN,
        )
        verified = VerifiedAttestationEvidence(
            evidence, VerifiedTokenEnvelope(envelope, evidence.claims)
        )
        return EvidenceVerificationResult(True, "verified", verified, evidence.claims)


def test_attestation_capability_records_appraisal_outcome():
    records = []
    capability = AttestationAppraisalCapability(
        _EvidenceVerifier(),
        _Appraiser(),
        recorder=lambda evidence, result: records.append(result),
    )
    assert asyncio.run(capability.appraise(AttestationEvidence("profile", {}))).trusted
    assert records[0].reason == "approved"


def test_security_event_capability_composes_transmit_receive_and_recording():
    event = SecurityEvent(
        "https://example/event",
        "https://issuer",
        ("receiver",),
        "jti",
        datetime.now(timezone.utc),
    )
    events = []
    deliveries = []
    replay_keys = set()

    class _Transmitter:
        def transmit(self, event, subscriber):
            return "a.b.c"

    class _Receiver:
        def receive(self, encoded):
            return event

    capability = SecurityEventsCapability(
        _Transmitter(),
        _Receiver(),
        events.append,
        lambda subscriber, value: SecurityEventSubscription(
            subscriber,
            (value.event_type,),
            "push",
        ),
        deliveries.append,
        lambda value: (
            value.token_id not in replay_keys
            and not replay_keys.add(value.token_id)
        ),
    )
    assert asyncio.run(capability.transmit(event, "receiver")) == "a.b.c"
    assert asyncio.run(capability.receive("a.b.c")) is event
    assert events == [event, event]
    assert deliveries[0].event_id == event.token_id
    assert deliveries[0].subscriber == "receiver"
    with pytest.raises(ValueError, match="replay"):
        asyncio.run(capability.receive("a.b.c"))


@pytest.mark.parametrize("format_, audience", [
    (WorkloadFormat.X509_SVID, ()), (WorkloadFormat.JWT_SVID, ("service",)),
])
def test_workload_capability_returns_verified_identity_not_raw_svid(format_, audience):
    identity = WorkloadIdentityRef("spiffe://example.org/workload/api")
    reference = WorkloadReference(WorkloadReferenceId("ref-1"), "process", "node-1", {"pid": 42})
    request = WorkloadCredentialRequest(reference, format_, audience)
    credential = WorkloadCredential(WorkloadCredentialId("id"), identity, format_, "token")
    calls = []

    class _Provider:
        def obtain(self, incoming):
            assert incoming == request
            calls.append("obtain")
            return WorkloadCredentialSet((credential,), "1")

    class _Verifier:
        def verify(self, received, expected):
            assert received is credential
            assert expected == identity
            calls.append("verify")
            return received.identity

    capability = WorkloadIdentityCapability(_Provider(), _Verifier())
    (received,) = capability.obtain_workload_credential(request).credentials
    assert capability.verify_workload_credential(received, identity) == identity
    assert calls == ["obtain", "verify"]
