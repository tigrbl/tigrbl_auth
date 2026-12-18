import pytest
from tba_concrete_credential_passkey import PasskeyCredential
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
def test_handle():
    x = PasskeyCredential(principal_id="me", credential_id="cid", public_key="pub")
    assert x.authenticator_ref(
        target=target, lookup=lambda *args: ref
    ) == ref and "handle" not in repr(x)
