import hashlib
import hmac
from dataclasses import dataclass

from .hotp import hotp

_HASHES = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}


@dataclass(frozen=True, slots=True)
class OTPProfile:
    kind: str = "totp"
    algorithm: str = "SHA1"
    digits: int = 6
    period: int = 30

    def __post_init__(self) -> None:
        if (
            self.kind not in ("hotp", "totp")
            or self.algorithm not in _HASHES
            or type(self.digits) is not int
            or self.digits not in (6, 8)
            or type(self.period) is not int
            or not 1 <= self.period <= 86400
            or (self.kind == "hotp" and (self.algorithm != "SHA1" or self.period != 30))
        ):
            raise ValueError("Unsupported OTP profile")

    def factor(self, position: int) -> int:
        if type(position) is not int or not 0 <= position < 2**64:
            raise ValueError("Invalid moving factor")
        return position if self.kind == "hotp" else position // self.period

    def code(self, seed: bytes, position: int) -> str:
        if type(seed) is not bytes or not 16 <= len(seed) <= 64:
            raise ValueError("Invalid seed")
        return hotp(
            seed,
            self.factor(position),
            digits=self.digits,
            algorithm=self.algorithm.lower(),
        )

    def matches(self, code: str, seed: bytes, position: int) -> bool:
        return (
            isinstance(code, str)
            and code.isascii()
            and len(code) == self.digits
            and hmac.compare_digest(self.code(seed, position), code)
        )
