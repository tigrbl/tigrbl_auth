"""Strict local HOTP and TOTP verification using explicit replay state."""

import base64
import binascii
import hashlib
import hmac
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, unquote, urlsplit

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
        block = hmac.digest(
            seed, self.factor(position).to_bytes(8, "big"), _HASHES[self.algorithm]
        )
        i = block[-1] & 15
        return str(
            (int.from_bytes(block[i : i + 4], "big") & 0x7FFFFFFF) % 10**self.digits
        ).zfill(self.digits)

    def matches(self, code: str, seed: bytes, position: int) -> bool:
        return (
            isinstance(code, str)
            and code.isascii()
            and len(code) == self.digits
            and hmac.compare_digest(self.code(seed, position), code)
        )


@dataclass(frozen=True, slots=True)
class Enrollment:
    profile: OTPProfile
    issuer: str
    account: str
    counter: int | None
    seed: bytes = field(repr=False)


def parse_otpauth(uri: str) -> Enrollment:
    """Trusted enrollment only. Do not serialize the result."""
    try:
        if (
            len(uri) > 4096
            or not uri.isprintable()
            or re.search(r"%(?![0-9a-fA-F]{2})", uri)
        ):
            raise ValueError
        parsed = urlsplit(uri)
        if (
            parsed.scheme != "otpauth"
            or parsed.netloc not in ("hotp", "totp")
            or parsed.fragment
            or not parsed.path.startswith("/")
            or "/" in parsed.path[1:]
        ):
            raise ValueError
        pairs = parse_qsl(
            parsed.query,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=6,
            errors="strict",
        )
        params = dict(pairs)
        if len(params) != len(pairs) or set(params) - {
            "secret",
            "algorithm",
            "period",
            "counter",
            "issuer",
            "digits",
        }:
            raise ValueError
        label = unquote(parsed.path[1:], errors="strict")
        prefix, sep, account = label.partition(":")
        account = account.lstrip() if sep else label
        issuer = params.get("issuer", prefix if sep else "")
        if (
            not account
            or not account.isprintable()
            or ":" in account
            or (issuer and (not issuer.isprintable() or ":" in issuer))
            or (sep and (not prefix or prefix != issuer))
        ):
            raise ValueError
        hotp = parsed.netloc == "hotp"
        if ("counter" in params) != hotp or (hotp and "period" in params):
            raise ValueError
        for k in ("digits", "counter", "period"):
            if k in params and not re.fullmatch(r"[0-9]{1,20}", params[k]):
                raise ValueError
        profile = OTPProfile(
            parsed.netloc,
            params.get("algorithm", "SHA1").upper(),
            int(params.get("digits", "6")),
            int(params.get("period", "30")),
        )
        counter = profile.factor(int(params["counter"])) if hotp else None
        text = params["secret"].upper()
        seed = base64.b32decode(text + "=" * (-len(text) % 8))
        if (
            not 16 <= len(seed) <= 64
            or base64.b32encode(seed).decode().rstrip("=") != text
        ):
            raise ValueError
        return Enrollment(profile, issuer, account, counter, seed)
    except (ValueError, KeyError, binascii.Error, UnicodeError):
        raise ValueError("Invalid OTP enrollment") from None
