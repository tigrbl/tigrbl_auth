from concurrent.futures import ThreadPoolExecutor

import pytest
from tba_concrete_credential_recovery_code_set import RecoveryCodeSetCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)
from tba_provider_authenticator_recovery_code_local import (
    RecoveryCodeLocalAuthenticator,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


member = CredentialRef("team", "one", 1)
item = RecoveryCodeSetCredential(binding=binding, members=(member,))


@pytest.mark.unit
def test_once():
    state = {(ref, member): True}
    provider = RecoveryCodeLocalAuthenticator(
        verify=lambda c, x: member if c == "ok" else None,
        consume=lambda r, m: state.pop((r, m), False),
        reserve_attempt=lambda _: True,
    )
    with ThreadPoolExecutor(2) as pool:
        assert (
            sum(pool.map(lambda _: provider.verify_recovery_code("ok", item), range(2)))
            == 1
        )
