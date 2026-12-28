"""Compact JWS serialization and verification for OAuth request objects."""

import base64
import hashlib
import hmac
import json
from typing import Any, Final, Iterable, Mapping
from tba_contracts_identity.oauth import RequestObjectPolicy


RFC9101_SPEC_URL: Final[str] = "https://www.rfc-editor.org/rfc/rfc9101"
SUPPORTED_JAR_ALG_VALUES: Final[tuple[str, ...]] = ("HS256", "HS384", "HS512")

ACTIVE_REQUEST_OBJECT_POLICY: Final[RequestObjectPolicy] = RequestObjectPolicy()


class RequestObjectValidationError(ValueError):
    """Raised when a request object violates the active bounded JAR profile."""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _json_dumps(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def _normalize_secret(secret: str | bytes | bytearray) -> bytes:
    if isinstance(secret, (bytes, bytearray)):
        return bytes(secret)
    return str(secret).encode("utf-8")


def _validate_algorithm(
    algorithm: str, *, policy: RequestObjectPolicy = ACTIVE_REQUEST_OBJECT_POLICY
) -> str:
    alg = str(algorithm or "").upper()
    if not alg:
        raise RequestObjectValidationError(
            f"missing JAR signing algorithm: {RFC9101_SPEC_URL}"
        )
    if alg == "NONE":
        raise RequestObjectValidationError(
            f"unsigned request objects are not accepted: {RFC9101_SPEC_URL}"
        )
    if alg not in policy.allowed_algs:
        raise RequestObjectValidationError(
            f"unsupported request-object signing algorithm {alg!r}; supported values: {', '.join(policy.allowed_algs)}"
        )
    return alg


def _hash_name_for_alg(algorithm: str) -> str:
    alg = _validate_algorithm(algorithm)
    if alg == "HS256":
        return "sha256"
    if alg == "HS384":
        return "sha384"
    return "sha512"


def _sign_compact_jws(
    payload: Mapping[str, Any], *, secret: str | bytes | bytearray, algorithm: str
) -> str:
    alg = _validate_algorithm(algorithm)
    header = {"alg": alg, "typ": "JWT"}
    signing_input = ".".join(
        (
            _b64url_encode(_json_dumps(header).encode("utf-8")),
            _b64url_encode(_json_dumps(dict(payload)).encode("utf-8")),
        )
    )
    signature = hmac.new(
        _normalize_secret(secret),
        signing_input.encode("ascii"),
        getattr(hashlib, _hash_name_for_alg(alg)),
    ).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def _verify_compact_jws(
    token: str,
    *,
    secret: str | bytes | bytearray,
    algorithms: Iterable[str] | None = None,
    policy: RequestObjectPolicy = ACTIVE_REQUEST_OBJECT_POLICY,
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        header_segment, payload_segment, signature_segment = token.split(".")
    except ValueError as exc:
        raise RequestObjectValidationError(
            f"invalid compact request object: {RFC9101_SPEC_URL}"
        ) from exc
    try:
        header = json.loads(_b64url_decode(header_segment).decode("utf-8"))
    except Exception as exc:
        raise RequestObjectValidationError(
            f"invalid request-object header encoding: {RFC9101_SPEC_URL}"
        ) from exc
    if not isinstance(header, dict):
        raise RequestObjectValidationError(
            f"invalid request-object header: {RFC9101_SPEC_URL}"
        )
    alg = _validate_algorithm(str(header.get("alg") or ""), policy=policy)
    allowlist = tuple(
        _validate_algorithm(item, policy=policy)
        for item in (algorithms or policy.allowed_algs)
    )
    if alg not in allowlist:
        raise RequestObjectValidationError(
            f"request-object signature algorithm {alg!r} is not permitted: {RFC9101_SPEC_URL}"
        )
    expected_sig = hmac.new(
        _normalize_secret(secret),
        f"{header_segment}.{payload_segment}".encode("ascii"),
        getattr(hashlib, _hash_name_for_alg(alg)),
    ).digest()
    try:
        actual_sig = _b64url_decode(signature_segment)
    except Exception as exc:
        raise RequestObjectValidationError(
            f"invalid request-object signature encoding: {RFC9101_SPEC_URL}"
        ) from exc
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise RequestObjectValidationError(
            f"request-object signature verification failed: {RFC9101_SPEC_URL}"
        )
    try:
        payload = json.loads(_b64url_decode(payload_segment).decode("utf-8"))
    except Exception as exc:
        raise RequestObjectValidationError(
            f"invalid request-object payload encoding: {RFC9101_SPEC_URL}"
        ) from exc
    if not isinstance(payload, dict):
        raise RequestObjectValidationError(
            f"request-object payload must be a JSON object: {RFC9101_SPEC_URL}"
        )
    return header, payload
