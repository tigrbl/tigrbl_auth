"""
tba_server_identity.security.security_deps
========================

Tigrbl dependency helpers used by the AuthN service itself
and by *any* downstream service that wishes to rely on AuthN’s
JWT / API-key semantics.

Exports
-------
get_current_principal   → dependency that returns an authenticated **User**
require_scope           → decorator enforcing coarse scopes

Both helpers are framework-thin and delegate API/service-key verification to
the principal-authentication capability composed by layer 60.
"""

from __future__ import annotations

from http import HTTPStatus as status
from tigrbl.core.crud.params import Header
from tigrbl.engine import HybridSession as AsyncSession
from tigrbl.requests import Request
from tigrbl.runtime.status import HTTPException
from tigrbl.security import Depends
from tba_runtime_identity.deployment import deployment_from_request

from tba_runtime_identity_storage.engine import get_db
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_provider_identity_jose.jwt_coder import JWTCoder, InvalidTokenError
from tba_storage_core.tables import User
from tba_server_identity.security.context import principal_var
from tba_server_identity.security.user_lookup import first_user_by_filters
from tba_server_identity.security.handler_records import (
    resolve_browser_session_record,
)
from tba_runtime_identity_storage.dpop_state import (
    check_and_store_dpop_replay,
    consume_dpop_nonce,
)
from tba_protocol_oauth.standards.bearer_token_usage import extract_bearer_token
from tba_protocol_oauth.standards.oauth_security_bcp import verify_access_token_sender_constraint_async
from tba_protocol_oauth.standards.mutual_tls_client_authentication import presented_certificate_thumbprint
from tba_contracts_identity.principals import PrincipalLike
from tba_runtime_identity.settings import settings
from tba_server_identity.security.api_key_authentication import authenticate_api_key


# ---------------------------------------------------------------------
# Capability composition + coder
# ---------------------------------------------------------------------
_jwt_coder: JWTCoder | None = None


async def _get_jwt_coder() -> JWTCoder:
    global _jwt_coder
    if _jwt_coder is None:
        _jwt_coder = await JWTCoder.async_default(
            revocation_checker=is_revoked_async,
        )
    return _jwt_coder


# ---------------------------------------------------------------------
# Tigrbl dependencies
# ---------------------------------------------------------------------
async def _user_from_jwt(token: str, db: AsyncSession, *, cert_thumbprint: str | None = None) -> User | None:
    try:
        payload = await (await _get_jwt_coder()).async_decode(token, cert_thumbprint=cert_thumbprint)
    except InvalidTokenError:
        return None

    return await first_user_by_filters(db, {"id": payload["sub"], "is_active": True})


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


# ---------------------------------------------------------------------
# NEW — AuthNProvider‑compatible helper
# ---------------------------------------------------------------------
async def get_principal(  # <-- Tigrbl calls this
    request: Request,
    authorization: str = Header("", alias="Authorization"),
    api_key: str | None = Header(None, alias="x-api-key"),
    dpop: str | None = Header(None, alias="DPoP"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Return a lightweight principal dict that Tigrbl understands:
        { "sub": "<user_id>", "tid": "<tenant_id>" }
    Raises HTTP 401 on failure.
    """
    user = await get_current_principal(  # reuse the existing logic
        request,
        authorization=authorization,
        api_key=api_key,
        dpop=dpop,
        db=db,
    )
    principal = {"sub": str(user.id), "tid": str(user.tenant_id)}

    # cache in both request.state and ContextVar
    request.state.principal = principal
    principal_var.set(principal)
    return principal


async def get_current_principal(  # type: ignore[override]
    request: Request,
    authorization: str = Header("", alias="Authorization"),
    api_key: str | None = Header(None, alias="x-api-key"),
    dpop: str | None = Header(None, alias="DPoP"),
    db: AsyncSession = Depends(get_db),
) -> PrincipalLike:
    """
    Resolve the request principal via **exactly one** of:

    1. `x-api-key:`  → ApiKeyBackend
    2. `Authorization: Bearer <jwt>`  → verified JWT

    On success
    ----------
    Returns the principal ORM instance (which satisfies ``Principal`` Protocol).

    On failure
    ----------
    Raises HTTP 401 (unauthenticated).
    """
    if api_key:
        if user := await _user_from_api_key(api_key, db):
            return user
    if user := await _user_from_browser_session(request, db):
        return user

    token = await extract_bearer_token(request, authorization)
    if token:
        cert_thumbprint = presented_certificate_thumbprint(request)
        user = await _user_from_jwt(token, db, cert_thumbprint=cert_thumbprint)
        if user:
            proof = dpop if isinstance(dpop, str) and dpop.strip() else None
            deployment = deployment_from_request(request, settings)
            try:
                payload = await (await _get_jwt_coder()).async_decode(token, cert_thumbprint=cert_thumbprint)
                await verify_access_token_sender_constraint_async(
                    request,
                    payload,
                    deployment,
                    access_token=token,
                    dpop_proof=proof,
                    replay_checker=lambda claims, ttl_s=300: check_and_store_dpop_replay(
                        db, claims, ttl_s=ttl_s
                    ),
                    nonce_consumer=lambda nonce, now=None: consume_dpop_nonce(db, nonce, now=now),
                )
            except InvalidTokenError:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")
            except Exception as exc:
                detail = getattr(exc, 'description', 'invalid token')
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail) from exc
            return user


    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "invalid or missing credentials",
        headers={"WWW-Authenticate": 'Bearer realm="authn"'},
    )


# Public re-exports
__all__ = [
    "get_current_principal",
    "get_principal",  # <- NEW
    "principal_var",  # <- used by row_filters
]
