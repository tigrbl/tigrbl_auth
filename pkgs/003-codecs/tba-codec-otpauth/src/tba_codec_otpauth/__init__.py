"""Strict local HOTP and TOTP verification using explicit replay state."""

import base64
import binascii
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit


@dataclass(frozen=True, slots=True)
class ProfileFields:
    kind: str
    algorithm: str
    digits: int
    period: int

    def __post_init__(self):
        if (
            self.kind not in ("hotp", "totp")
            or self.algorithm not in ("SHA1", "SHA256", "SHA512")
            or self.digits not in (6, 8)
            or not 1 <= self.period <= 86400
            or (self.kind == "hotp" and (self.algorithm != "SHA1" or self.period != 30))
        ):
            raise ValueError()


@dataclass(frozen=True, slots=True)
class Enrollment:
    profile: ProfileFields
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
        profile = ProfileFields(
            parsed.netloc,
            params.get("algorithm", "SHA1").upper(),
            int(params.get("digits", "6")),
            int(params.get("period", "30")),
        )
        counter = int(params["counter"]) if hotp else None
        if hotp and counter >= 2**64:
            raise ValueError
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


def encode_otpauth(enrollment: Enrollment, *, allow_export=False):
    if allow_export is not True:
        raise PermissionError("explicit approval required")
    e = enrollment
    p = e.profile
    label = (quote(e.issuer, safe="") + ":" if e.issuer else "") + quote(
        e.account, safe=""
    )
    fields = {
        "secret": base64.b32encode(e.seed).decode().rstrip("="),
        "issuer": e.issuer,
        "algorithm": p.algorithm,
        "digits": p.digits,
    }
    if p.kind == "hotp":
        fields["counter"] = e.counter
    else:
        fields["period"] = p.period
    uri = "otpauth://" + p.kind + "/" + label + "?" + urlencode(fields, quote_via=quote)
    if parse_otpauth(uri) != e:
        raise ValueError("invalid enrollment")
    return uri


def decode_secret(secret: str) -> bytes:
    if not isinstance(secret, str) or not secret:
        raise ValueError("A Base32 secret is required.")
    try:
        return base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid Base32 secret.") from None


def provisioning_uri(secret: str, account: str, issuer: str) -> str:
    """Encode the interoperable SHA-1, six-digit, 30-second TOTP profile."""
    if not account or not issuer:
        raise ValueError("Account and issuer labels are required.")
    key = base64.b32encode(decode_secret(secret)).decode("ascii").rstrip("=")
    label = f"{quote(issuer, safe='')}:{quote(account, safe='')}"
    return (
        "otpauth://totp/"
        + label
        + "?"
        + urlencode({"secret": key, "issuer": issuer}, quote_via=quote)
    )
