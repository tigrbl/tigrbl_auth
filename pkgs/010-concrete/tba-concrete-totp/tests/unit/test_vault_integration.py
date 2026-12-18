import pytest
from tba_concrete_totp import OTPProfile


@pytest.mark.unit
def test_vectors():
    assert OTPProfile(digits=8).code(b"12345678901234567890", 59) == "94287082"
