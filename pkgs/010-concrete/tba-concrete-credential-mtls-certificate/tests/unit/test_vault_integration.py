import pytest
from tba_concrete_credential_mtls_certificate import MtlsCertificateCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


@pytest.mark.unit
def test_bind():
    x = MtlsCertificateCredential(
        id="id", principal_id="me", version=1, certificate_thumbprint="abc"
    )
    policy = CredentialConstraints("login", 100, ("x-api-key",))
    assert (
        x.bind(
            reference=ref,
            target=target,
            constraints=policy,
            chain=ref,
            signer=ref,
            verify_pair=lambda *a: True,
        ).reference
        == ref
    )
    with pytest.raises(PermissionError):
        x.bind(
            reference=CredentialRef("team", "id", 2),
            target=target,
            constraints=policy,
            chain=ref,
            signer=ref,
            verify_pair=lambda *a: True,
        )
