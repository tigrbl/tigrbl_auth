import pytest
from tba_concrete_credential_oauth_access_token import OAuthAccessTokenCredential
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


item = OAuthAccessTokenCredential(
    binding=binding, issuer="https://issuer.test", client_id="app"
)
item.check(request, current=ref, now=1)


@pytest.mark.unit
def test_invalid():
    with pytest.raises(ValueError):
        OAuthAccessTokenCredential(binding=binding, issuer="", client_id="app")
    with pytest.raises(PermissionError):
        item.check(request, current=ref, now=100)
