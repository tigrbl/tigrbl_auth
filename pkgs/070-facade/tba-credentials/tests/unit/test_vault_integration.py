import pytest
from tba_credentials import BoundCredentialBase, CredentialBundle, CredentialRef


@pytest.mark.unit
def test_exports():
    assert (
        issubclass(CredentialBundle, BoundCredentialBase)
        and CredentialRef("t", "id", 1).revision == 1
    )
