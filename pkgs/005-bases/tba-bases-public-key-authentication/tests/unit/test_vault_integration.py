import pytest
from tba_bases_public_key_authentication.authenticator import LocalAuthenticatorBase
from tba_contracts_public_key_authentication.authenticator import CeremonyRequest

q = CeremonyRequest("example.test", "https://example.test", b"x" * 32, b"me", 100)


@pytest.mark.unit
def test_expired():
    with pytest.raises(PermissionError):
        LocalAuthenticatorBase(
            store=None,
            signer=None,
            interaction=None,
            allowed_origins=(),
            clock=lambda: 100,
        ).check(q)
