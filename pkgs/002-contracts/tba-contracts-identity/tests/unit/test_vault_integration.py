import pytest
from tba_contracts_identity.bindings import CredentialRef


@pytest.mark.unit
def test_revision():
    with pytest.raises(ValueError):
        CredentialRef("a", "x", 0)
