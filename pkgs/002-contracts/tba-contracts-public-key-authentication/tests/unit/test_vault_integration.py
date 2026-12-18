import pytest
from tba_contracts_public_key_authentication.authenticator import CeremonyRequest

q = CeremonyRequest("example.test", "https://example.test", b"x" * 32, b"me", 100)


@pytest.mark.unit
def test_defaults():
    assert q.require_verification and not q.credential_ids
