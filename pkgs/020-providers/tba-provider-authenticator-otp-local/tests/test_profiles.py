import base64
import pytest
from tba_provider_authenticator_otp_local import (
    OTPProfile,
    OtpLocalAuthenticator,
    parse_otpauth,
)

SEED = b"12345678901234567890"


def test_counter_and_replay():
    profile = OTPProfile("hotp")
    assert [profile.code(SEED, i) for i in range(3)] == ["755224", "287082", "359152"]
    used = set()

    def consume(factor):
        if factor in used:
            return False
        used.add(factor)
        return True

    provider = OtpLocalAuthenticator()
    ctx = {"profile": profile, "position": 0, "consume": consume}
    assert not provider.verify_otp("000000", SEED, context=ctx)
    assert provider.verify_otp("755224", SEED, context=ctx)
    assert not provider.verify_otp("755224", SEED, context=ctx)
    assert not provider.verify_otp("755224", SEED)


@pytest.mark.parametrize(
    "alg,length,expected",
    [("SHA1", 20, "94287082"), ("SHA256", 32, "46119246"), ("SHA512", 64, "90693936")],
)
def test_totp(alg, length, expected):
    profile = OTPProfile(algorithm=alg, digits=8)
    assert profile.code((SEED * 4)[:length], 59) == expected


def test_enrollment():
    secret = base64.b32encode(SEED).decode()
    uri = "otpauth://totp/Example:user?issuer=Example&secret=" + secret + "&period=60"
    result = parse_otpauth(uri)
    assert result.profile.code(result.seed, 60) == "287082"
    assert secret not in repr(result) and SEED.decode() not in repr(result)
    for suffix in ("&secret=x", "&counter=2", "&unknown=x", "&issuer=Other"):
        with pytest.raises(ValueError, match="Invalid OTP enrollment"):
            parse_otpauth(uri + suffix)


def test_invalid_context_cannot_consume():
    def fail(factor):
        raise AssertionError("invalid positions must not be consumed")

    for position in (None, -1, True, 2**64):
        assert not OtpLocalAuthenticator().verify_otp(
            "755224",
            SEED,
            context={
                "profile": OTPProfile(kind="hotp"),
                "position": position,
                "consume": fail,
            },
        )
