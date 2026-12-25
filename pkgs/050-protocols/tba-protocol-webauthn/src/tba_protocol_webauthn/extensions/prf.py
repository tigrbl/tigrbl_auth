"""WebAuthn L3 PRF extension. Evaluation remains inside the client/authenticator."""

from __future__ import annotations

from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Mapping
from hashlib import sha256

from ..configuration import WebAuthnConfiguration
from ..features import WebAuthnFeature


def _encode(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _bytes(value: object) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        raw = urlsafe_b64decode(value + "=" * (-len(value) % 4))
        if _encode(raw) == value:
            return raw
    raise ValueError("PRF values must be bytes or canonical unpadded base64url")


def _values(data: object) -> dict[str, bytes]:
    if (
        not isinstance(data, Mapping)
        or "first" not in data
        or set(data) - {"first", "second"}
    ):
        raise ValueError("Expected first and optional second PRF inputs")
    return {name: _bytes(value) for name, value in data.items()}


def validate_prf(
    value: object, *, creation: bool = False, allowed_ids: tuple[bytes, ...] = ()
) -> dict[str, object]:
    """Normalize JSON or byte-preserving input. Credential keys are always base64url."""
    if not isinstance(value, Mapping) or set(value) - {"eval", "evalByCredential"}:
        raise ValueError("Invalid PRF extension")
    result: dict[str, object] = {}
    if "eval" in value:
        result["eval"] = _values(value["eval"])
    if "evalByCredential" in value:
        by_id = value["evalByCredential"]
        if creation or not isinstance(by_id, Mapping) or (by_id and not allowed_ids):
            raise ValueError(
                "Per-credential inputs require an authentication allow list"
            )
        allowed = {_encode(raw) for raw in allowed_ids if raw}
        if set(by_id) - allowed:
            raise ValueError("PRF credential outside allowCredentials")
        result["evalByCredential"] = {key: _values(pair) for key, pair in by_id.items()}
    return result


def prf_options(
    config: WebAuthnConfiguration | None,
    value: object,
    *,
    creation: bool,
    allowed_ids: tuple[bytes, ...] = (),
) -> dict[str, object]:
    if value is None:
        return {}
    if not config or not config.feature_enabled(WebAuthnFeature.PRF):
        raise ValueError("Enable PRF in a Level 3 configuration")
    return {"prf": validate_prf(value, creation=creation, allowed_ids=allowed_ids)}


def prf_salts(
    value: object,
    *,
    credential_id: bytes | None = None,
    allowed_ids: tuple[bytes, ...] = (),
) -> tuple[bytes, ...]:
    """Client adapter only. Browser APIs take the original inputs, not these salts."""
    inputs = validate_prf(
        value, creation=credential_id is None, allowed_ids=allowed_ids
    )
    pair = inputs.get("eval")
    if credential_id is not None:
        if allowed_ids and credential_id not in allowed_ids:
            raise ValueError("Selected credential outside allowCredentials")
        overrides = inputs.get("evalByCredential")
        if isinstance(overrides, Mapping):
            pair = overrides.get(_encode(credential_id), pair)
    if not isinstance(pair, Mapping):
        return ()
    return tuple(
        sha256(b"WebAuthn PRF\x00" + pair[key]).digest()
        for key in ("first", "second")
        if key in pair
    )


def prf_capability(output: object, *, creation: bool) -> dict[str, bool]:
    """Project only safe capability metadata. Never persist client key material."""
    if not isinstance(output, Mapping) or set(output) - {"enabled", "results"}:
        raise ValueError("Invalid PRF output")
    enabled = output.get("enabled")
    if (creation and type(enabled) is not bool) or (
        not creation and "enabled" in output
    ):
        raise ValueError("PRF enabled is a registration result only")
    if "results" in output:
        if enabled is False or any(
            len(v) != 32 for v in _values(output["results"]).values()
        ):
            raise ValueError("Invalid PRF results")
    return {"enabled": enabled} if isinstance(enabled, bool) else {}
