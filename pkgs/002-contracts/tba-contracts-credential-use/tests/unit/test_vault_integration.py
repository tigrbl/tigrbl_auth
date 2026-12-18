import pytest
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
def test_boundary():
    for origin in (
        "https://*.test",
        "https://me@example.test",
        "https://example.test/",
    ):
        with pytest.raises(ValueError):
            CredentialTarget("team", origin)
    with pytest.raises(ValueError):
        CredentialBinding(CredentialRef("other", "id", 1), target, binding.constraints)
