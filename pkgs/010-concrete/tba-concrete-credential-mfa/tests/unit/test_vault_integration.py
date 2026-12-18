import pytest
from tba_concrete_credential_mfa import MfaCredential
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
def test_profile():
    with pytest.raises(ValueError):
        MfaCredential(principal_id="me").bind_otp(
            reference=ref,
            target=target,
            constraints=binding.constraints,
            profile=None,
            seed=ref,
        )
