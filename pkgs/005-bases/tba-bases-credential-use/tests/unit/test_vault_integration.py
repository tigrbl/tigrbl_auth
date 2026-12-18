import pytest
from tba_bases_credential_use import BoundCredentialBase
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
def test_stale():
    x = BoundCredentialBase(binding=binding)
    for r, t in [(ref, 100), (CredentialRef("team", "id", 2), 1)]:
        with pytest.raises(PermissionError):
            x.check(request, current=r, now=t)
