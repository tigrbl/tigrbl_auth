"""RFC 8693 token-exchange orchestration over normalized capabilities."""

from __future__ import annotations

from typing import Any, Dict, Final
from urllib.parse import parse_qs

from tigrbl import Request
from tigrbl.runtime.status import HTTPException, status
from tba_contracts_identity.oauth.exchange import (
    TokenExchangeContext,
    TokenExchangeRequest,
    TokenExchangeResponse,
    TokenExchangeSenderConstraint,
)
from tba_runtime_identity.settings import settings
from tba_runtime_identity.deployment import deployment_from_request
from tba_provider_identity_jose.jwt_coder import JWTCoder
from tba_protocol_oauth.standards.resource_indicators import select_resource_indicator
from tba_protocol_oauth.standards.resource_verifier_contract import (
    build_protected_resource_verifier_contract,
)
from tba_protocol_oauth.standards.authorization_server_metadata import ISSUER
from tba_protocol_oauth.standards.oauth_security_bcp import (
    TOKEN_EXCHANGE_GRANT_TYPE,
    OAuthPolicyViolation,
    dpop_proof_from_request,
    validate_sender_constraint_async,
)
from tba_runtime_identity_storage.dpop_state import (
    check_and_store_dpop_replay,
    consume_dpop_nonce,
)
from tba_capability_token_exchange import TokenExchangeCapability

from tba_runtime_identity_storage.ops.audit import append_audit_event_async
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_runtime_identity_storage.token_persistence import upsert_token_record_async

from . import token_request as _token_endpoint


from ._exchange_client import (
    _AuthenticatedExchangeClient as _AuthenticatedExchangeClient,
    _authenticate_exchange_client,
    _single_form_value,
)
from ._exchange_claims import (
    SUPPORTED_SUBJECT_TOKEN_TYPES as SUPPORTED_SUBJECT_TOKEN_TYPES,
)
from ._exchange_claims import _actor_claim as _actor_claim
from ._exchange_execution import execute_exchange

RFC8693_SPEC_URL: Final[str] = "https://www.rfc-editor.org/rfc/rfc8693"
SUPPORTED_REQUESTED_TOKEN_TYPES: Final[tuple[str, ...]] = (
    "urn:ietf:params:oauth:token-type:access_token",
    "access_token",
)


_jwt_coder: JWTCoder | None = None


async def _get_jwt_coder() -> JWTCoder:
    global _jwt_coder
    if _jwt_coder is not None:
        candidate = _jwt_coder
        if callable(candidate) and not hasattr(candidate, "async_decode"):
            candidate = candidate()
        if hasattr(candidate, "__await__"):
            candidate = await candidate
        return candidate
    _jwt_coder = await JWTCoder.async_default(
        revocation_checker=is_revoked_async,
    )
    return _jwt_coder


def _parse_form(request: Request) -> Dict[str, str | list[str]]:
    body = getattr(request, "body", b"") or b""
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    payload: Dict[str, str | list[str]] = {}
    for key, values in parsed.items():
        payload[key] = values[-1] if len(values) == 1 else values
    return payload


def _normalize_requested_token_type(value: Any) -> str:
    requested = str(value or SUPPORTED_REQUESTED_TOKEN_TYPES[0])
    if requested not in SUPPORTED_REQUESTED_TOKEN_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": "unsupported requested_token_type",
            },
        )
    return requested


def _header_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


async def token_exchange(
    *,
    request: Request,
    db: object,
    dpop: str | None = None,
) -> dict[str, object]:
    """Materialize an RFC 8693 request and delegate normalized execution."""

    deployment = deployment_from_request(request, settings)
    _token_endpoint._enforce_tls(request, deployment)
    if not deployment.flag_enabled("enable_rfc8693"):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"RFC 8693 disabled: {RFC8693_SPEC_URL}"
        )
    data = _parse_form(request)
    if _single_form_value(data, "grant_type") != TOKEN_EXCHANGE_GRANT_TYPE:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "unsupported_grant_type"}
        )
    client = await _authenticate_exchange_client(
        request=request,
        db=db,
        data=data,
        deployment=deployment,
    )
    requested_token_type = _normalize_requested_token_type(
        _single_form_value(data, "requested_token_type")
    )
    try:
        resources = data.get("resource", ())
        resource_values = (
            tuple(str(item) for item in resources)
            if isinstance(resources, list)
            else ((str(resources),) if resources else ())
        )
        exchange_request = TokenExchangeRequest(
            subject_token=_single_form_value(data, "subject_token") or "",
            subject_token_type=(_single_form_value(data, "subject_token_type") or ""),
            actor_token=_single_form_value(data, "actor_token") or None,
            actor_token_type=_single_form_value(data, "actor_token_type") or None,
            resources=resource_values,
            audience=_single_form_value(data, "audience") or None,
            scope=_single_form_value(data, "scope") or None,
            requested_token_type=requested_token_type,
            delegation_grant_id=(
                (_single_form_value(data, "delegation_grant_id") or "").strip() or None
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_request", "error_description": str(exc)},
        ) from exc

    try:
        if exchange_request.resources:
            select_resource_indicator(
                list(exchange_request.resources),
                audience=exchange_request.audience,
            )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_target"},
        ) from exc

    try:
        sender_constraint = await validate_sender_constraint_async(
            request,
            deployment,
            dpop_proof=_header_value(dpop) or dpop_proof_from_request(request),
            replay_checker=lambda claims, ttl_s=300: check_and_store_dpop_replay(
                db, claims, ttl_s=ttl_s
            ),
            nonce_consumer=lambda nonce, now=None: consume_dpop_nonce(
                db, nonce, now=now
            ),
        )
    except OAuthPolicyViolation as exc:
        raise HTTPException(
            exc.status_code, {"error": exc.error, "error_description": exc.description}
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "invalid_dpop_proof"}
        ) from exc

    verifier_contract = build_protected_resource_verifier_contract(deployment)
    protected_resource_identifier = (
        getattr(deployment, "protected_resource_identifier", None)
        or settings.protected_resource_identifier
    )
    context = TokenExchangeContext(
        issuer=str(deployment.issuer or ISSUER),
        protected_resource_identifier=(
            str(protected_resource_identifier)
            if protected_resource_identifier
            else None
        ),
        sender_constraint=TokenExchangeSenderConstraint(
            mechanism=sender_constraint.mechanism,
            token_type=sender_constraint.token_type,
            confirmation_claim=sender_constraint.confirmation_claim,
            certificate_thumbprint=sender_constraint.cert_thumbprint,
        ),
        verifier_logic_id=verifier_contract.verifier_logic_id,
        required_claims=tuple(verifier_contract.required_claims),
        client_id=client.client_id,
        client_tenant_id=client.tenant_id,
        allowed_scopes=client.allowed_scopes,
        allowed_audiences=client.allowed_audiences,
    )
    result = await token_exchange_capability.exchange(
        exchange_request,
        context=context,
    )
    return result.to_mapping()


async def _exchange_token(
    request: TokenExchangeRequest,
    context: TokenExchangeContext,
) -> TokenExchangeResponse:
    """Execute normalized exchange semantics and durable observation."""

    return await execute_exchange(
        request,
        context,
        get_jwt_coder=_get_jwt_coder,
        persist_record=upsert_token_record_async,
        append_event=append_audit_event_async,
    )


token_exchange_capability = TokenExchangeCapability(_exchange_token)


__all__ = [
    "RFC8693_SPEC_URL",
    "SUPPORTED_REQUESTED_TOKEN_TYPES",
    "TOKEN_EXCHANGE_GRANT_TYPE",
    "TokenExchangeCapability",
    "token_exchange",
    "token_exchange_capability",
]
