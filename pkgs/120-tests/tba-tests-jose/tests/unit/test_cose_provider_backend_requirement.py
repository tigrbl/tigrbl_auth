import pytest

from tba_contracts_protected_envelope import (
    EnvelopeProtectionRequest,
    EnvelopeVerificationRequest,
)
from tba_primitives_identity import ProtectedEnvelopeKind
from tba_provider_cose_cryptography import CoseSign1CryptographyProvider


def test_cose_provider_refuses_to_claim_signing_or_verification_without_backends():
    provider = CoseSign1CryptographyProvider()
    request = EnvelopeProtectionRequest(
        ProtectedEnvelopeKind.COSE_SIGN1, b"payload", {1: -7, 4: "missing"}, "missing"
    )
    with pytest.raises(LookupError, match="unknown COSE signing key"):
        provider.protect(request)

    # A correctly signed envelope must still fail without its verification key.
    from cryptography.hazmat.primitives.asymmetric import ec

    signer = CoseSign1CryptographyProvider({"missing": ec.generate_private_key(ec.SECP256R1())})
    envelope = signer.protect(request)
    result = provider.verify(EnvelopeVerificationRequest(envelope))
    assert not result.valid
    assert not result.key_resolved
    assert not result.cryptographic_valid
