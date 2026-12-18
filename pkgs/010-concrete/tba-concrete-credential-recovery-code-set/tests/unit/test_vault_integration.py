import pytest
from tba_concrete_credential_recovery_code_set import RecoveryCodeSetCredential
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


member = CredentialRef("team", "one", 1)
item = RecoveryCodeSetCredential(binding=binding, members=(member,))


@pytest.mark.unit
def test_generation():
    with pytest.raises(ValueError):
        RecoveryCodeSetCredential(
            binding=binding, members=(CredentialRef("team", "one", 2),)
        )
