import pytest
from tba_concrete_mfa_factor import MfaFactor


@pytest.mark.unit
def test_link():
    x = MfaFactor(
        factor_id="a",
        subject_id="b",
        tenant_id="t",
        method="otp",
        bound_credential_id="c",
    )
    with pytest.raises(PermissionError):
        x.check_link(tenant="u", subject="b", credential="c", method="otp")
