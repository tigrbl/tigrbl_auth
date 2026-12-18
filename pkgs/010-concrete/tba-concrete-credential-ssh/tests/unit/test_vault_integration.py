import pytest
from tba_concrete_credential_ssh import SSHCredential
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


item = SSHCredential(binding=binding, user="me", trust=ref, signer=ref)
item.check(request, current=ref, now=1)


@pytest.mark.unit
def test_invalid():
    with pytest.raises(ValueError):
        SSHCredential(binding=binding, user="", trust=ref, signer=ref)
    with pytest.raises(PermissionError):
        item.check(request, current=ref, now=100)
