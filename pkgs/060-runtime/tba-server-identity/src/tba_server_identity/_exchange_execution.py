"""Execute a normalized exchange against issuer and persistence services."""

from __future__ import annotations

from typing import Any, Dict
from uuid import UUID

from tigrbl.runtime.status import HTTPException, status
from tba_contracts_identity.oauth.exchange import (
    TokenExchangeContext,
    TokenExchangeRequest,
    TokenExchangeResponse,
)
from tba_primitives_identity.errors import InvalidTokenError
from tba_provider_security_authorization_provenance_builder import (
    build_authorization_decision_trace,
    build_delegation_provenance,
)
from tba_protocol_oauth.standards.resource_indicators import select_resource_indicator


from ._exchange_claims import (
    _actor_claim,
    _audience_values,
    _hash_token,
    _scope_value,
    _validate_presented_token_type,
    _validate_source_claims,
)


async def execute_exchange(
    request: TokenExchangeRequest,
    context: TokenExchangeContext,
    *,
    get_jwt_coder,
    persist_record,
    append_event,
) -> TokenExchangeResponse:
    """Execute normalized exchange semantics and durable observation."""

    if not context.client_id or not context.allowed_audiences:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            {
                "error": "invalid_client",
                "error_description": "authenticated exchange client required",
            },
        )
    _validate_presented_token_type(
        request.subject_token_type,
        token_name="subject_token",
    )
    jwt = await get_jwt_coder()
    try:
        subject_claims = await jwt.async_decode(
            request.subject_token,
            cert_thumbprint=context.sender_constraint.certificate_thumbprint,
            verify_exp=True,
            issuer=context.issuer,
            audience=context.allowed_audiences,
        )
    except (InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_request", "error_description": "invalid subject_token"},
        ) from exc
    _validate_source_claims(
        subject_claims,
        context=context,
        token_name="subject_token",
    )

    actor_claims: dict[str, Any] | None = None
    if request.actor_token:
        _validate_presented_token_type(
            request.actor_token_type,
            token_name="actor_token",
        )
        try:
            actor_claims = await jwt.async_decode(
                request.actor_token,
                cert_thumbprint=context.sender_constraint.certificate_thumbprint,
                verify_exp=True,
                issuer=context.issuer,
                audience=context.allowed_audiences,
            )
        except (InvalidTokenError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {
                    "error": "invalid_request",
                    "error_description": "invalid actor_token",
                },
            ) from exc
        _validate_source_claims(
            actor_claims,
            context=context,
            token_name="actor_token",
        )

    try:
        selection = (
            select_resource_indicator(
                list(request.resources),
                audience=request.audience,
            )
            if request.resources
            else None
        )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "invalid_target"}
        ) from exc

    audience = (
        (selection.audience if selection is not None else None)
        or request.audience
        or context.protected_resource_identifier
    )
    if audience not in set(context.allowed_audiences):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_target"},
        )
    if audience not in _audience_values(subject_claims.get("aud")):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_target",
                "error_description": "target is not authorized by subject_token",
            },
        )

    source_scope, source_scope_values = _scope_value(
        subject_claims.get("scope"),
        token_name="subject_token",
    )
    requested_scope, requested_scope_values = _scope_value(
        request.scope,
        token_name="requested",
    )
    scope = requested_scope if request.scope else source_scope
    effective_scope_values = (
        requested_scope_values if request.scope else source_scope_values
    )
    if not effective_scope_values.issubset(source_scope_values):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_scope",
                "error_description": "requested scope exceeds subject_token scope",
            },
        )
    if context.allowed_scopes and not effective_scope_values.issubset(
        context.allowed_scopes
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_scope",
                "error_description": "requested scope exceeds client policy",
            },
        )

    source_actor_claims = (
        subject_claims.get("act")
        if isinstance(subject_claims.get("act"), dict)
        else None
    )
    source_actor = _actor_claim(source_actor_claims)
    actor = _actor_claim(actor_claims) if actor_claims is not None else source_actor
    if actor_claims is not None:
        if source_actor is None or source_actor != actor:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {
                    "error": "invalid_request",
                    "error_description": "actor_token is not authorized by subject_token",
                },
            )
        subject_tenant = subject_claims.get("tid")
        actor_tenant = actor_claims.get("tid")
        if (
            subject_tenant is not None
            and actor_tenant is not None
            and str(subject_tenant) != str(actor_tenant)
        ):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {
                    "error": "invalid_request",
                    "error_description": "actor_token tenant does not match subject_token",
                },
            )
    exchange_mode = (
        "delegation"
        if actor and actor.get("sub") != str(subject_claims.get("sub") or "")
        else "impersonation"
    )
    signed_delegation_grant_id = (
        str(subject_claims.get("delegation_grant_id") or "").strip() or None
    )
    if request.delegation_grant_id and (
        request.delegation_grant_id != signed_delegation_grant_id
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": "delegation grant is not authorized by subject_token",
            },
        )
    if exchange_mode == "delegation" and signed_delegation_grant_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": "delegation grant is required",
            },
        )
    authorization_trace = build_authorization_decision_trace(
        tenant_id=str(subject_claims.get("tid") or ""),
        subject=str(subject_claims.get("sub") or ""),
        issuer=context.issuer,
        audience=audience,
        resource=selection.resource if selection is not None else None,
        scope=scope,
        subject_token_type=request.subject_token_type,
        requested_token_type=str(request.requested_token_type),
        exchange_mode=exchange_mode,
        actor_subject=actor.get("sub") if actor else None,
        source_issuer=str(subject_claims.get("iss") or ""),
        sender_constraint=context.sender_constraint.mechanism,
        verifier_logic_id=context.verifier_logic_id,
        required_claims=context.required_claims,
    )
    delegation_provenance = build_delegation_provenance(
        subject_token=request.subject_token,
        actor_token=request.actor_token,
        subject_claims=subject_claims,
        actor_claims=actor_claims,
        authorization_trace=authorization_trace,
        audience=audience,
        resource=selection.resource if selection is not None else None,
        exchange_mode=exchange_mode,
        sender_constraint=context.sender_constraint.mechanism,
    )
    delegation_grant_id = signed_delegation_grant_id
    delegation_token_linkage: dict[str, Any] | None = None
    if delegation_grant_id:
        delegation_token_linkage = {
            "delegation_grant_id": delegation_grant_id,
            "authorization_trace_id": authorization_trace["decision_key"],
            "delegation_provenance_id": delegation_provenance["lineage_id"],
            "actor_subject": actor.get("sub") if actor else None,
            "subject": str(subject_claims.get("sub") or ""),
            "exchange_mode": exchange_mode,
            "source_token_hash": _hash_token(request.subject_token),
            "actor_token_hash": _hash_token(request.actor_token),
        }
    jwt_kwargs: Dict[str, Any] = {
        "scope": scope,
        "act": actor,
        "subject_token_type": request.subject_token_type,
        "requested_token_type": request.requested_token_type,
        "issuer": context.issuer,
        "audience": audience,
        "exchange_mode": exchange_mode,
        "source_issuer": subject_claims.get("iss"),
        "client_id": context.client_id,
    }
    if context.sender_constraint.confirmation_claim:
        jwt_kwargs["cnf"] = context.sender_constraint.confirmation_claim
    access_token = await jwt.async_sign(
        sub=str(subject_claims.get("sub")),
        tid=str(subject_claims.get("tid"))
        if subject_claims.get("tid") is not None
        else None,
        cert_thumbprint=context.sender_constraint.certificate_thumbprint,
        **jwt_kwargs,
    )
    persisted_claims: Dict[str, Any] = {
        "sub": str(subject_claims.get("sub") or ""),
        "tid": str(subject_claims.get("tid"))
        if subject_claims.get("tid") is not None
        else None,
        "scope": scope,
        "iss": context.issuer,
        "aud": audience,
        "kind": "access",
        "requested_token_type": request.requested_token_type,
        "subject_token_type": request.subject_token_type,
        "source_issuer": subject_claims.get("iss"),
        "client_id": context.client_id,
        "exchange_mode": exchange_mode,
        "authorization_trace": authorization_trace,
        "delegation_provenance": delegation_provenance,
    }
    if delegation_token_linkage is not None:
        persisted_claims["delegation_token_linkage"] = delegation_token_linkage
        persisted_claims["delegation_grant_id"] = delegation_grant_id
        delegation_provenance["delegation_grant_id"] = delegation_grant_id
    if actor is not None:
        persisted_claims["act"] = actor
    if context.sender_constraint.confirmation_claim:
        persisted_claims["cnf"] = context.sender_constraint.confirmation_claim
    await persist_record(
        access_token,
        persisted_claims,
        token_kind="access",
        token_type_hint="access_token",
    )
    await append_event(
        tenant_id=UUID(context.client_tenant_id),
        actor_client_id=UUID(context.client_id),
        event_type="oauth2.token_exchange.issued",
        target_type="token",
        target_id=str(subject_claims.get("sub") or ""),
        details={
            "subject_token_type": request.subject_token_type,
            "requested_token_type": request.requested_token_type,
            "audience": audience,
            "resource": selection.resource if selection is not None else None,
            "resources": list(selection.resources) if selection is not None else [],
            "exchange_mode": exchange_mode,
            "actor_subject": actor.get("sub") if actor else None,
            "subject_issuer": subject_claims.get("iss"),
            "sender_constraint": context.sender_constraint.mechanism,
            "authorization_trace_decision_key": authorization_trace["decision_key"],
            "authorization_trace_request_hash": authorization_trace["request_hash"],
            "delegation_lineage_id": delegation_provenance["lineage_id"],
            "delegation_grant_id": delegation_grant_id,
            "delegation_token_linkage": delegation_token_linkage,
        },
        request_id=authorization_trace["request_hash"],
    )
    return TokenExchangeResponse(
        access_token=access_token,
        issued_token_type=str(request.requested_token_type),
        token_type=context.sender_constraint.token_type,
        scope=scope,
        audience=audience,
        exchange_mode=exchange_mode,
    )
