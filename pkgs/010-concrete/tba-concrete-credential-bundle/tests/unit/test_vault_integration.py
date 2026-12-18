import pytest
from tba_concrete_credential_bundle import CredentialBundle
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


item = CredentialBundle(
    binding=binding, factors=(CredentialRef("team", "password", 1),)
)
item.check(request, current=ref, now=1)


@pytest.mark.unit
def test_invalid():
    with pytest.raises(ValueError):
        CredentialBundle(binding=binding, factors=(ref,))
    with pytest.raises(PermissionError):
        item.check(request, current=ref, now=100)
