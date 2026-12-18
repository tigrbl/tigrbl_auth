from dataclasses import dataclass, field

from tba_codec_otpauth import parse_otpauth as parse_fields
from tba_concrete_totp import OTPProfile


@dataclass(frozen=True, slots=True)
class Enrollment:
    profile: OTPProfile
    issuer: str
    account: str
    counter: int | None
    seed: bytes = field(repr=False)


def parse_otpauth(uri):
    value = parse_fields(uri)
    p = value.profile
    return Enrollment(
        OTPProfile(p.kind, p.algorithm, p.digits, p.period),
        value.issuer,
        value.account,
        value.counter,
        value.seed,
    )
