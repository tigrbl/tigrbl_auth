import pytest
from tba_provider_authenticator_totp_local import TotpLocalAuthenticator


@pytest.mark.unit
def test_budget():
    assert not TotpLocalAuthenticator().accept(
        "0", None, reserve_attempt=lambda: False, consume=lambda _: True
    )
