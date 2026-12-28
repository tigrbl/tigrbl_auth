"""OAuth/OIDC authorization orchestration independent of route mounting."""

from __future__ import annotations

import inspect
import json
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from html import escape
from secrets import token_urlsafe
from typing import Any
from urllib.parse import urlencode
from uuid import UUID, uuid4

from tigrbl import HTMLResponse, RedirectResponse, Request, field_value
from tigrbl.runtime.status import HTTPException, status
from tba_runtime_identity_storage.ops.consents import list_consents_for_user
from tba_runtime_identity_storage.ops.oauth_state import (
    persist_authorization_code,
    read_client_registration,
)


from ._authorization_inputs import (
    _coerce_multi_value,
    _resolve_pushed_authorization_request,
    _resolve_request_object,
)
from .client_registration_support import DEFAULT_CLIENT_SCOPES


_DEFAULT_CLIENT_SCOPE_SET = frozenset(DEFAULT_CLIENT_SCOPES)


def _scope_set(value: object) -> frozenset[str]:
    if not isinstance(value, str):
        return frozenset()
    return frozenset(value.split())


def _claim_scopes(claims: Mapping[str, object]) -> frozenset[str]:
    required: set[str] = set()
    for target in ("id_token", "userinfo"):
        if target not in claims:
            continue
        target_claims = claims.get(target)
        if not isinstance(target_claims, Mapping):
            raise ValueError(f"{target} claims must be an object")
        if "email" in target_claims:
            required.add("email")
        if any(key in target_claims for key in ("name", "preferred_username")):
            required.add("profile")
    return frozenset(required)


async def _client_scope_ceiling(db: Any, client_id: UUID) -> frozenset[str]:
    aggregate = await read_client_registration(
        {"payload": {"client_id": client_id}, "db": db}
    )
    if aggregate is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    metadata = field_value(aggregate.get("registration"), "registration_metadata")
    if metadata is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    if not isinstance(metadata, Mapping):
        return frozenset()
    registered_scope = metadata.get("scope")
    if registered_scope is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    return _scope_set(registered_scope)


def _consent_is_active(row: object, *, now: datetime) -> bool:
    if field_value(row, "state") != "active":
        return False
    if field_value(row, "revoked_at") is not None:
        return False
    expires_at = field_value(row, "expires_at")
    if expires_at is None:
        return True
    if not isinstance(expires_at, datetime):
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > now


async def _consented_scopes(
    db: Any,
    *,
    user_id: UUID,
    tenant_id: UUID,
    client_id: UUID,
) -> frozenset[str]:
    rows = await list_consents_for_user(
        {
            "payload": {"user_id": user_id, "tenant_id": tenant_id},
            "db": db,
        }
    )
    now = datetime.now(timezone.utc)
    approved: set[str] = set()
    for row in rows:
        if (
            str(field_value(row, "user_id")) != str(user_id)
            or str(field_value(row, "tenant_id")) != str(tenant_id)
            or str(field_value(row, "client_id")) != str(client_id)
            or not _consent_is_active(row, now=now)
        ):
            continue
        approved.update(_scope_set(field_value(row, "scope")))
    return frozenset(approved)


async def authorize_request(
    *, request: Request, db: Any, params: dict[str, Any]
) -> Any:
    from tba_protocol_oauth.standards.authorization_server_metadata import (
        ISSUER,
    )
    from tba_protocol_oauth.standards.issuer_identification import (
        authorization_response_issuer,
    )
    from tba_protocol_oauth.standards.native_apps import (
        validate_native_authorization_request,
    )
    from tba_protocol_oauth.standards.oauth_security_bcp import (
        OAuthPolicyViolation,
        assert_authorization_request_allowed,
        runtime_security_profile,
    )
    from tba_protocol_oauth.standards.pushed_authorization_requests import (
        consume_pushed_authorization_request,
    )
    from tba_protocol_oauth.standards.resource_indicators import (
        extract_resource,
    )
    from tba_protocol_oauth.standards.rich_authorization_requests import (
        normalize_authorization_details,
    )
    from tba_protocol_oidc.id_token import mint_id_token, oidc_hash
    from tba_protocol_oidc.standards.session_mgmt import (
        session_state_for_client,
    )
    from tba_runtime_identity.deployment import deployment_from_request
    from tba_runtime_identity.http_standards.cookies import issue_session_cookie
    from tba_runtime_identity.settings import settings
    from tba_server_identity.rest.shared import _jwt, _require_tls
    from tba_server_identity.security.handler_records import (
        bind_browser_session_client_record,
        maybe_rotate_browser_session_cookie_record,
        read_handler_record,
        resolve_browser_session_record,
        update_handler_record,
    )
    from tba_storage_oauth.tables import Client
    from tba_storage_oauth.tables import (
        PushedAuthorizationRequest,
    )
    from tba_storage_principals.tables import User

    deployment = deployment_from_request(request, settings)
    _require_tls(request, deployment=deployment)
    policy = runtime_security_profile(deployment)

    params = dict(params)
    params["_frontchannel_request"] = True
    params, par_row = await _resolve_pushed_authorization_request(db, params)
    params = await _resolve_request_object(params, deployment)

    try:
        assert_authorization_request_allowed(params, deployment)
    except OAuthPolicyViolation as exc:
        raise HTTPException(
            exc.status_code, {"error": exc.error, "error_description": exc.description}
        ) from exc

    response_type = params.get("response_type")
    client_id = params.get("client_id")
    redirect_uri = params.get("redirect_uri")
    scope = params.get("scope")
    if not all((response_type, client_id, redirect_uri, scope)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"})

    response_mode = params.get("response_mode")
    state = params.get("state")
    nonce = params.get("nonce")
    code_challenge = params.get("code_challenge")
    code_challenge_method = params.get("code_challenge_method")
    prompt = params.get("prompt")
    max_age = params.get("max_age")
    login_hint = params.get("login_hint")
    claims = params.get("claims")
    authorization_details = params.get("authorization_details")
    resources = _coerce_multi_value(params.get("resource"))

    if max_age is not None:
        try:
            max_age = int(max_age)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
            ) from exc
        if max_age < 0:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
            )

    rts = set(str(response_type).split())
    allowed = {"code", "token", "id_token"}
    if not rts or not rts.issubset(allowed):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "unsupported_response_type"}
        )

    scopes = set(str(scope).split())
    if "openid" not in scopes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_scope"})
    if "id_token" in rts and not nonce:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"})

    try:
        client_uuid = UUID(str(client_id))
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
        ) from exc

    client = await read_handler_record(Client, db, client_uuid)
    if client is None or redirect_uri not in (client.redirect_uris or "").split():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"})

    if par_row is not None and par_row.client_id not in {None, client_uuid}:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "invalid_request_uri"}
        )
    if not scopes.issubset(await _client_scope_ceiling(db, client_uuid)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_scope"})

    session = await resolve_browser_session_record(db, request, deployment=deployment)
    if login_hint and session and session.username != login_hint:
        session = None
    prompts = set(str(prompt).split()) if prompt else set()
    if "login" in prompts:
        session = None
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"error": "login_required"})
    session_user = await read_handler_record(User, db, session.user_id)
    if session_user is None or bool(
        getattr(session_user, "must_change_password", False)
    ):
        raise HTTPException(
            428,
            {
                "error": "password_change_required",
                "error_description": "the temporary password must be changed before authorization",
            },
        )
    app_state = getattr(getattr(request, "app", None), "state", None)
    directory_policy = getattr(app_state, "tba_directory_sign_in_policy", None)
    if directory_policy is not None and not await directory_policy.allows(
        client_uuid, client.tenant_id, session.user_id
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"error": "access_denied"})

    if max_age is not None:
        auth_time = session.auth_time
        if auth_time is not None and auth_time.tzinfo is None:
            auth_time = auth_time.replace(tzinfo=timezone.utc)
        if auth_time is None or datetime.now(timezone.utc) - auth_time > timedelta(
            seconds=max_age
        ):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, {"error": "login_required"}
            )

    try:
        validate_native_authorization_request(
            redirect_uri=str(redirect_uri),
            response_type=str(response_type),
            code_challenge=code_challenge,
            code_challenge_method=code_challenge_method,
        )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {"error": "invalid_request", "error_description": str(exc)},
        ) from exc
    if code_challenge_method and code_challenge_method != "S256":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"})
    if policy.pkce_s256_required and (
        not code_challenge or code_challenge_method != "S256"
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": "FAPI authorization requests require PKCE S256",
            },
        )

    mode = response_mode or ("fragment" if rts & {"token", "id_token"} else "query")
    if mode not in {"query", "fragment", "form_post"}:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {"error": "unsupported_response_mode"}
        )

    requested_claims: dict[str, Any] | None = None
    if claims:
        try:
            parsed = claims if isinstance(claims, dict) else json.loads(str(claims))
            if not isinstance(parsed, dict):
                raise ValueError
            requested_claims = parsed
            if not _claim_scopes(parsed).issubset(scopes):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, {"error": "invalid_scope"}
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
            ) from exc

    resource_audience: str | None = None
    if resources:
        try:
            resource_audience = extract_resource(resources)
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_target"}
            ) from exc

    parsed_authorization_details: list[dict[str, Any]] | None = None
    if authorization_details:
        if not deployment.flag_enabled("enable_rfc9396"):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
            )
        try:
            binding = normalize_authorization_details(
                authorization_details,
                resource=resource_audience,
                audience=resource_audience,
            )
            parsed_authorization_details = binding.details
            if resource_audience is None and binding.audience is not None:
                resource_audience = binding.audience
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, {"error": "invalid_request"}
            ) from exc

    consented_scopes = await _consented_scopes(
        db,
        user_id=session.user_id,
        tenant_id=session.tenant_id,
        client_id=client_uuid,
    )
    if not scopes.issubset(consented_scopes):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "error": "consent_required",
                "error_description": "active user consent does not cover the requested scopes",
            },
        )

    await bind_browser_session_client_record(db, session.id, client_id=client_uuid)
    session.client_id = client_uuid
    user_sub = str(session.user_id)
    tenant_id = str(session.tenant_id)
    scope_str = " ".join(sorted(scopes))
    params_out: list[tuple[str, str]] = []
    code: str | None = None
    access: str | None = None

    auth_code_claims: dict[str, Any] | None = dict(requested_claims or {})
    if resource_audience is not None:
        auth_code_claims["_resource"] = resource_audience
    if parsed_authorization_details is not None:
        auth_code_claims["_authorization_details"] = parsed_authorization_details
    if params.get("_dpop_jkt"):
        auth_code_claims["_dpop_jkt"] = str(params["_dpop_jkt"])
    if params.get("_mtls_thumbprint"):
        auth_code_claims["_mtls_thumbprint"] = str(params["_mtls_thumbprint"])

    if "code" in rts:
        code_uuid = uuid4()
        await persist_authorization_code(
            {
                "db": db,
                "payload": {
                    "id": code_uuid,
                    "user_id": UUID(user_sub),
                    "tenant_id": UUID(tenant_id),
                    "client_id": client_uuid,
                    "session_id": session.id,
                    "redirect_uri": str(redirect_uri),
                    "code_challenge": code_challenge,
                    "nonce": nonce,
                    "scope": scope_str,
                    "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
                    "claims": auth_code_claims or None,
                },
            }
        )
        commit = getattr(db, "commit", None)
        if callable(commit):
            committed = commit()
            if inspect.isawaitable(committed):
                await committed
        code = str(code_uuid)
        params_out.append(("code", code))

    if "token" in rts:
        jwt_kwargs: dict[str, Any] = {"scope": scope_str}
        if resource_audience is not None:
            jwt_kwargs["audience"] = resource_audience
        access = await _jwt.async_sign(sub=user_sub, tid=tenant_id, **jwt_kwargs)
        params_out.append(("access_token", access))
        params_out.append(("token_type", "bearer"))

    if "id_token" in rts:
        extra_claims: dict[str, Any] = {
            "tid": tenant_id,
            "typ": "id",
            "sid": str(session.id),
            "auth_time": int(session.auth_time.timestamp()),
        }
        if requested_claims and "id_token" in requested_claims:
            user_obj = await read_handler_record(User, db, UUID(user_sub))
            idc = requested_claims["id_token"]
            if "email" in idc and "email" in scopes:
                extra_claims["email"] = user_obj.email if user_obj else ""
            if "profile" in scopes and any(
                k in idc for k in ("name", "preferred_username")
            ):
                extra_claims["name"] = session.username
        if access:
            extra_claims["at_hash"] = oidc_hash(access)
        if code:
            extra_claims["c_hash"] = oidc_hash(code)
        id_token = await mint_id_token(
            sub=user_sub,
            aud=str(client_id),
            nonce=nonce,
            issuer=str(deployment.issuer or ISSUER),
            **extra_claims,
        )
        params_out.append(("id_token", id_token))

    session_state = session_state_for_client(
        session,
        client_id=str(client_id),
        redirect_uri=str(redirect_uri),
        deployment=deployment,
    )
    if session_state:
        params_out.append(("session_state", session_state))
    if policy.authorization_response_iss_required:
        params_out.append(
            authorization_response_issuer(str(deployment.issuer or ISSUER))
        )
    if state:
        params_out.append(("state", str(state)))

    if par_row is not None and getattr(par_row, "consumed_at", None) is None:
        consume_pushed_authorization_request(par_row)
        await update_handler_record(
            PushedAuthorizationRequest,
            db,
            par_row.id,
            {"consumed_at": par_row.consumed_at},
        )

    rotated_secret = await maybe_rotate_browser_session_cookie_record(db, session)

    if mode == "fragment":
        response = RedirectResponse(
            f"{redirect_uri}#{urlencode(params_out)}" if params_out else redirect_uri
        )
    elif mode == "form_post":
        inputs = "".join(
            f'<input type="hidden" name="{escape(k, quote=True)}" '
            f'value="{escape(v, quote=True)}" />'
            for k, v in params_out
        )
        script_nonce = token_urlsafe(32)
        body = (
            "<!DOCTYPE html><html><body>"
            + f'<form method="post" action="{escape(str(redirect_uri), quote=True)}">'
            + f"{inputs}</form>"
            + f'<script nonce="{script_nonce}">'
            + "document.forms[0].submit()</script></body></html>"
        )
        response = HTMLResponse(
            content=body,
            headers={
                "Content-Security-Policy": (
                    "default-src 'none'; base-uri 'none'; "
                    f"script-src 'nonce-{script_nonce}'"
                )
            },
        )
    else:
        response = RedirectResponse(
            f"{redirect_uri}?{urlencode(params_out)}" if params_out else redirect_uri
        )

    if rotated_secret:
        issue_session_cookie(
            response,
            session_id=session.id,
            secret=rotated_secret,
            expires_at=session.expires_at,
        )
    return response


__all__ = ["authorize_request"]
