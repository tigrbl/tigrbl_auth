import pytest
from tba_concrete_credential_oauth_refresh_token import OAuthRefreshTokenCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)
from tba_protocol_oauth.client_lifecycle import ClientRegistration

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


@pytest.mark.unit
def test_rotation():
    x = OAuthRefreshTokenCredential(
        binding=binding, issuer="https://issuer.test", client_id="app", grant_id="grant"
    )
    owner = ClientRegistration(x.issuer, x.client_id)
    state = [x]

    def commit(old, new):
        if state[0] != old:
            return False
        state[0] = new
        return True

    y = owner.rotate(x, commit=commit, now=1)
    with pytest.raises(PermissionError):
        owner.rotate(x, commit=commit, now=1)
    owner.revoke(y, commit=commit)
    with pytest.raises(PermissionError):
        owner.rotate(y, commit=commit, now=1)
