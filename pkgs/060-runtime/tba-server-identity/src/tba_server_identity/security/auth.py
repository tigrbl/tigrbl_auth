"""Certified-core auth dependency helpers."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from http import HTTPStatus as status
from tigrbl.core.crud.params import Header
from tigrbl.engine import HybridSession as AsyncSession
from tigrbl.requests import Request
from tigrbl.runtime.status import HTTPException
from tigrbl.security import Depends
from tba_runtime_identity.deployment import deployment_from_request
from tba_runtime_identity.settings import settings
from tba_server_identity.security.context import principal_var
from tba_server_identity.security.user_lookup import first_user_by_filters
from tba_server_identity.security.handler_records import (
    resolve_browser_session_record,
)
from tba_provider_identity_jose.jwt_coder import JWTCoder, InvalidTokenError
from tba_protocol_oauth.standards.mutual_tls_client_authentication import presented_certificate_thumbprint
from tba_runtime_identity_storage.dpop_state import (
    check_and_store_dpop_replay,
    consume_dpop_nonce,
)
from tba_protocol_oauth.standards.bearer_token_usage import extract_bearer_token
from tba_protocol_oauth.standards.oauth_security_bcp import verify_access_token_sender_constraint_async
from tba_contracts_identity.principals import PrincipalLike
from tba_storage_core.tables import User
from tba_runtime_identity_storage.engine import get_db
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_server_identity.security.api_key_authentication import authenticate_api_key

_jwt_coder: JWTCoder | None = None


async def _get_jwt_coder() -> JWTCoder:
    global _jwt_coder
    if _jwt_coder is None:
        _jwt_coder = await JWTCoder.async_default(
            revocation_checker=is_revoked_async,
        )
    return _jwt_coder


async def _user_from_jwt_payload(
    payload: Mapping[str, object],
    db: AsyncSession,
    *,
    tenant_id: str | None = None,
) -> User | None:
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        return None
    filters: dict[str, object] = {"id": subject, "is_active": True}
    if tenant_id is not None:
        filters["tenant_id"] = tenant_id
    user = await first_user_by_filters(db, filters)
    if tenant_id is not None and str(getattr(user, "tenant_id", "")) != tenant_id:
        return None
    return user


async def _user_from_jwt(token: str, db: AsyncSession, *, cert_thumbprint: str | None = None) -> User | None:
    try:
        payload = await (await _get_jwt_coder()).async_decode(token, cert_thumbprint=cert_thumbprint)
    except InvalidTokenError:
        return None
    return await _user_from_jwt_payload(payload, db)


async def _user_from_api_key(raw_key: str, db: AsyncSession) -> PrincipalLike | None:
    return await authenticate_api_key(raw_key, db)


async def _user_from_browser_session(request: Request, db: AsyncSession) -> User | None:
    deployment = deployment_from_request(request, settings)
    session = await resolve_browser_session_record(
        db, request, deployment=deployment
    )
    if session is None:
        return None
    return await first_user_by_filters(
        db,
        {
            "id": session.user_id,
            "is_active": True,
            "must_change_password": False,
        },
    )


async def get_principal(
    request: Request,
    authorization: str = Header("", alias="Authorization"),
    api_key: str | None = Header(None, alias="x-api-key"),
    dpop: str | None = Header(None, alias="DPoP"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    user = await get_current_principal(
        request,
        authorization=authorization,
        api_key=api_key,
        dpop=dpop,
        db=db,
    )
    principal = {"sub": str(user.id), "tid": str(user.tenant_id)}
    request.state.principal = principal
    principal_var.set(principal)
    return principal


async def get_current_principal(
    request: Request,
    authorization: str = Header("", alias="Authorization"),
    api_key: str | None = Header(None, alias="x-api-key"),
    dpop: str | None = Header(None, alias="DPoP"),
    db: AsyncSession = Depends(get_db),
) -> PrincipalLike:
    return await resolve_current_principal(
        request,
        authorization=authorization,
        api_key=api_key,
        dpop=dpop,
        db=db,
    )


async def resolve_current_principal(
    request: Request,
    *,
    authorization: str,
    api_key: str | None,
    dpop: str | None,
    db: AsyncSession,
    expected_token_audience: str | None = None,
    expected_token_issuer: str | None = None,
    required_token_type: str | None = None,
    required_token_scopes: Collection[str] = (),
    require_token_tenant_match: bool = False,
) -> PrincipalLike:
    if api_key:
        if user := await _user_from_api_key(api_key, db):
            return user
    if user := await _user_from_browser_session(request, db):
        return user
    token = await extract_bearer_token(request, authorization)
    if token:
        cert_thumbprint = presented_certificate_thumbprint(request)
        try:
            payload = await (await _get_jwt_coder()).async_decode(
                token,
                cert_thumbprint=cert_thumbprint,
                audience=expected_token_audience,
                issuer=expected_token_issuer,
            )
        except InvalidTokenError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc

        if required_token_type is not None and payload.get("typ") != required_token_type:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")

        required_scopes = frozenset(required_token_scopes)
        raw_scope = payload.get("scope")
        token_scopes = (
            frozenset(raw_scope.split()) if isinstance(raw_scope, str) else frozenset()
        )
        if not required_scopes.issubset(token_scopes):
            scope = " ".join(sorted(required_scopes))
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "insufficient scope",
                headers={
                    "WWW-Authenticate": (
                        f'Bearer error="insufficient_scope", scope="{scope}"'
                    )
                },
            )

        token_tenant = payload.get("tid")
        if require_token_tenant_match and (
            not isinstance(token_tenant, str) or not token_tenant
        ):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")
        user = await _user_from_jwt_payload(
            payload,
            db,
            tenant_id=(
                token_tenant
                if require_token_tenant_match and isinstance(token_tenant, str)
                else None
            ),
        )
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")

        try:
            await verify_access_token_sender_constraint_async(
                request,
                payload,
                deployment_from_request(request, settings),
                access_token=token,
                dpop_proof=dpop,
                replay_checker=lambda claims, ttl_s=300: check_and_store_dpop_replay(
                    db, claims, ttl_s=ttl_s
                ),
                nonce_consumer=lambda nonce, now=None: consume_dpop_nonce(db, nonce, now=now),
            )
        except Exception as exc:
            detail = getattr(exc, 'description', 'invalid token')
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail) from exc

        return user
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "invalid or missing credentials",
        headers={"WWW-Authenticate": 'Bearer realm="authn"'},
    )


__all__ = [
    "get_current_principal",
    "get_principal",
    "principal_var",
    "resolve_current_principal",
]
