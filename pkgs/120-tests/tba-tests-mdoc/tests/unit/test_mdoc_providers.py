import cbor2
from hashlib import sha256

from tba_contracts_identity.digital_credentials import (
    CredentialFormat,
    CredentialIssuanceRequest,
    CredentialVerificationRequest,
)
from tba_provider_mdoc_issuer import MdocIssuerProvider
from tba_provider_mdoc_verifier import MdocVerifierProvider
from tba_concrete_cose import CoseSign1Envelope


def _encode(value):
    return cbor2.dumps(dict(value), canonical=True)


def _decode(value):
    return cbor2.loads(value)


class _CoseFixture:
    """Exercise the injected mdoc signer and verifier ports independently of key I/O."""

    def sign1(self, payload, protected):
        assert protected == {1: -7}
        return CoseSign1Envelope(b"COSE" + payload, payload, protected)

    def verify1(self, encoded, external_aad, profile):
        return encoded.startswith(b"COSE") and external_aad == b"" and profile == "mdoc-issuer"


def _request():
    item = {
        "digestID": 0,
        "random": b"random",
        "elementIdentifier": "family_name",
        "elementValue": "Doe",
    }
    mso = {
        "version": "1.0",
        "digestAlgorithm": "SHA-256",
        "valueDigests": {"org.iso.18013.5.1": {0: sha256(_encode(item)).digest()}},
        "deviceKeyInfo": {"deviceKey": {"kty": 2}},
        "docType": "org.iso.18013.5.1.mDL",
        "validityInfo": {
            "signed": "2026-01-01T00:00:00Z",
            "validFrom": "2026-01-01T00:00:00Z",
            "validUntil": "2027-01-01T00:00:00Z",
        },
    }
    return CredentialIssuanceRequest(
        "mdl",
        CredentialFormat("mso_mdoc", "application/mdl"),
        subject="did:example:alice",
        attributes={
            "mdoc": {
                "docType": "org.iso.18013.5.1.mDL",
                "issuerSigned": {
                    "nameSpaces": {"org.iso.18013.5.1": [item]},
                },
            },
            "mobile_security_object": mso,
        },
    )


def test_mdoc_issuer_and_verifier_compose_cbor_cose_and_digest_validation():
    issuance = MdocIssuerProvider(_CoseFixture(), _encode, -7).issue(_request())
    assert issuance.credential is not None
    verifier = MdocVerifierProvider(
        _CoseFixture(),
        _encode,
        _decode,
        lambda encoded: encoded.removeprefix(b"COSE"),
    )
    result = verifier.verify(
        CredentialVerificationRequest(
            issuance.credential,
            CredentialFormat("mso_mdoc", "application/mdl"),
        )
    )
    assert result.valid
    assert result.claims["org.iso.18013.5.1"]["family_name"] == "Doe"


def test_mdoc_verifier_rejects_tampered_issuer_signed_item():
    issuance = MdocIssuerProvider(_CoseFixture(), _encode, -7).issue(_request())
    raw = _decode(issuance.credential.payload)
    raw["issuerSigned"]["nameSpaces"]["org.iso.18013.5.1"][0]["elementValue"] = (
        "Mallory"
    )
    tampered = type(issuance.credential)(
        issuance.credential.format,
        _encode(raw),
        subject=issuance.credential.subject,
    )
    verifier = MdocVerifierProvider(
        _CoseFixture(), _encode, _decode, lambda encoded: encoded.removeprefix(b"COSE")
    )
    result = verifier.verify(CredentialVerificationRequest(tampered, tampered.format))
    assert not result.valid and "digest mismatch" in result.errors[0]
