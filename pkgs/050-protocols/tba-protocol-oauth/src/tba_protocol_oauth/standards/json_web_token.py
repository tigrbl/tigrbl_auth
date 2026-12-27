"""RFC 7519 - JSON Web Token (JWT).

The canonical helpers use the environment-backed ``JWTCoder`` implementation so
signing and verification always follow the configured asymmetric-key policy.
"""

from __future__ import annotations

import threading
from typing import Any, Final

from tba_contracts_identity.protocol_configuration import (
    protocol_settings as settings,
)
from tba_protocol_oauth.jwtoken import JWTCoder

RFC7519_SPEC_URL: Final[str] = "https://www.rfc-editor.org/rfc/rfc7519"


def _call_runtime(operation):
    def _call():
        return operation(JWTCoder.default())

    result: dict[str, Any] = {}

    def _worker() -> None:
        try:
            result["value"] = _call()
        except Exception as exc:
            result["error"] = exc

    try:
        import asyncio

        asyncio.get_running_loop()
    except RuntimeError:
        return _call()

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result.get("value")


def encode_jwt(**claims: Any) -> str:
    """Encode *claims* as a JWT string."""
    if not settings.enable_rfc7519:
        raise RuntimeError(f"RFC 7519 support disabled: {RFC7519_SPEC_URL}")
    sub = claims.pop("sub", "")
    return _call_runtime(lambda coder: coder.sign(sub=sub, **claims))


def decode_jwt(token: str) -> dict[str, Any]:
    """Decode and verify *token* returning the claims dictionary."""
    if not settings.enable_rfc7519:
        raise RuntimeError(f"RFC 7519 support disabled: {RFC7519_SPEC_URL}")
    return _call_runtime(lambda coder: coder.decode(token, verify_revocation=False))


__all__ = ["encode_jwt", "decode_jwt", "RFC7519_SPEC_URL"]
