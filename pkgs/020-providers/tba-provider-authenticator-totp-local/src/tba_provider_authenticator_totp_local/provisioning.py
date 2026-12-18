"""Base32 secrets and authenticator enrollment URLs."""

import base64
import secrets

from tba_codec_otpauth import decode_secret, provisioning_uri

__all__ = ["decode_secret", "new_secret", "provisioning_uri"]


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")
