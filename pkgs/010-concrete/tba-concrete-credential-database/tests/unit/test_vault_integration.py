import pytest
from tba_concrete_credential_database import DatabaseCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "db://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


item = DatabaseCredential(
    binding=binding, driver="postgres", database="db", principal="me", auth=ref
)
item.check(request, current=ref, now=1)


@pytest.mark.unit
def test_invalid():
    with pytest.raises(ValueError):
        DatabaseCredential(
            binding=binding,
            driver="postgres://password",
            database="db",
            principal="me",
            auth=ref,
        )
    with pytest.raises(PermissionError):
        item.check(request, current=ref, now=100)
