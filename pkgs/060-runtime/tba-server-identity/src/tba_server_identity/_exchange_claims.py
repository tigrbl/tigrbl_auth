"""Validation and extraction of claims in RFC 8693 exchanges."""

from __future__ import annotations

import hashlib
from typing import Any, Final

from tigrbl.runtime.status import HTTPException, status
from tba_contracts_identity.oauth.exchange import (
    TokenExchangeContext,
)


SUPPORTED_SUBJECT_TOKEN_TYPES: Final[tuple[str, ...]] = (
    "urn:ietf:params:oauth:token-type:access_token",
    "access_token",
)


def _actor_claim(actor_claims: dict[str, Any] | None) -> dict[str, str] | None:
    if not actor_claims:
        return None
    actor_sub = str(actor_claims.get("sub") or "")
    if not actor_sub:
        return None
    return {"sub": actor_sub}


def _hash_token(value: str | None) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _audience_values(value: object) -> set[str]:
    if isinstance(value, str):
        return {value} if value else set()
    if isinstance(value, (list, tuple)) and all(
        isinstance(item, str) for item in value
    ):
        return {item for item in value if item}
    return set()


def _scope_value(value: object, *, token_name: str) -> tuple[str | None, set[str]]:
    if value is None or value == "":
        return None, set()
    if not isinstance(value, str):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"invalid {token_name} scope claim",
            },
        )
    normalized = " ".join(value.split())
    return (normalized or None), set(normalized.split())


def _validate_source_claims(
    claims: dict[str, Any],
    *,
    context: TokenExchangeContext,
    token_name: str,
) -> None:
    missing_claims = tuple(
        claim
        for claim in context.required_claims
        if claims.get(claim) is None or claims.get(claim) == ""
    )
    if missing_claims:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": (
                    f"{token_name} missing required claims: "
                    + ", ".join(missing_claims)
                ),
            },
        )
    if not context.client_tenant_id or claims.get("tid") != context.client_tenant_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_grant"})
    if claims.get("iss") != context.issuer:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"invalid {token_name} issuer",
            },
        )
    if claims.get("typ") != "access" or not str(claims.get("sub") or ""):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"invalid {token_name} token type",
            },
        )
    if not _audience_values(claims.get("aud")).intersection(context.allowed_audiences):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"invalid {token_name} audience",
            },
        )


def _validate_presented_token_type(value: str | None, *, token_name: str) -> None:
    if value not in SUPPORTED_SUBJECT_TOKEN_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"unsupported {token_name}_type",
            },
        )
