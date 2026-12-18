import pytest
from tba_codec_otpauth import encode_otpauth, parse_otpauth

value = parse_otpauth("otpauth://totp/demo?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
assert parse_otpauth(encode_otpauth(value, allow_export=True)) == value


@pytest.mark.unit
def test_export():
    with pytest.raises(PermissionError):
        encode_otpauth(value)
    with pytest.raises(ValueError):
        parse_otpauth(encode_otpauth(value, allow_export=True) + "&digits=6")
