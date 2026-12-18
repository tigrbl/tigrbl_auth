import pytest
from tba_capability_mfa_challenge import FactorPlan


@pytest.mark.unit
def test_plan():
    p = FactorPlan("id", ("a", "b"), 10, 1)
    args = {"now": 1, "verify": lambda *args: "same", "commit": lambda *args: True}
    assert p.advance(**args).advance(**args).state == "denied"
    assert p.advance(**args, cancel=True).state == "cancelled"
    assert p.advance(**dict(args, now=10)).state == "expired"
