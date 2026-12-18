import pytest
from tba_concrete_credential_ssh_certificate import SSHCertificateCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "ssh://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


item = SSHCertificateCredential(
    binding=binding,
    principals=("me",),
    authority=ref,
    signer=ref,
    valid_from=0,
    valid_until=2,
)
item.check(request, current=ref, now=1)


@pytest.mark.unit
def test_invalid():
    with pytest.raises(ValueError):
        SSHCertificateCredential(
            binding=binding,
            principals=(),
            authority=ref,
            signer=ref,
            valid_from=0,
            valid_until=2,
        )
    with pytest.raises(PermissionError):
        item.check(request, current=ref, now=100)
