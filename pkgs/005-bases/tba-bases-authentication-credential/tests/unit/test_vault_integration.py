import pytest
from tba_bases_authentication_credential import CredentialBase
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)
from tba_contracts_identity.credentials import CredentialKind

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


@pytest.mark.unit
def test_projection():
    x = CredentialBase(
        id="id",
        principal_id="me",
        kind=CredentialKind.PASSWORD,
        secret_digest="canary",
        version=1,
    )
    assert "canary" not in repr(
        x.project(reference=ref, target=target, constraints=binding.constraints)
    )
