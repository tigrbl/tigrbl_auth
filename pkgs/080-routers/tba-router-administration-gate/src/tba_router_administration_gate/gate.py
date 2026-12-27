from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import secrets
from typing import Any, Iterable

from tigrbl.security import APIKey, HTTPBearer, Security
from tba_primitives_identity import (
    headers_from_scope as _headers,
    json_response as _json_response,
)
from tba_runtime_identity.deployment import ResolvedDeployment
from tba_runtime_identity.http_standards.admin_security import (
    ADMIN_API_KEY_ENV,
    ADMIN_API_KEY_HEADER,
    ADMIN_BEARER_SCHEME,
    ADMIN_HEADER_SCHEME,
    ADMIN_SECURITY_REQUIREMENT,
    ADMIN_SECURITY_SCHEMES,
)

ADMIN_OPENAPI_SECURITY_DEPENDENCIES = (
    Security(
        APIKey(
            scheme_name=ADMIN_HEADER_SCHEME,
            name="X-API-Key",
            auto_error=False,
        )
    ),
    Security(
        HTTPBearer(
            scheme_name=ADMIN_BEARER_SCHEME,
            auto_error=False,
        )
    ),
)
logger = logging.getLogger(__name__)

_EXPLICIT_ADMIN_REST_PREFIXES = {
    "/admin/identities": "admin_identities",
}


def _extract_credential(scope: dict[str, Any]) -> str | None:
    headers = _headers(scope)
    api_key = headers.get(ADMIN_API_KEY_HEADER)
    if api_key:
        return api_key
    authorization = headers.get("authorization", "")
    prefix = "bearer "
    if authorization.lower().startswith(prefix):
        token = authorization[len(prefix) :].strip()
        return token or None
    return None


def _control_plane_enabled(deployment: ResolvedDeployment) -> bool:
    return any(
        bool(deployment.surfaces.get(name, False))
        for name in (
            "surface_admin_enabled",
            "surface_diagnostics_enabled",
        )
    )


def _derive_admin_verifier(credential: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", credential.encode("utf-8"), salt, 600_000)


def _bootstrap_verifier(
    settings_obj: object | None, enabled: bool, salt: bytes
) -> bytes | None:
    configured = os.environ.get(ADMIN_API_KEY_ENV) or getattr(
        settings_obj, "admin_api_key", None
    )
    if configured:
        return _derive_admin_verifier(str(configured), salt)
    if not enabled:
        return None

    key = secrets.token_urlsafe(32)
    logger.warning(
        "Generated an in-memory bootstrap admin API key for local control-plane "
        "surfaces. Set TBA_AUTH_ADMIN_API_KEY to replace it."
    )
    return _derive_admin_verifier(key, salt)


def _path_has_prefix(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}/")


def _platform_admin_raw_table_path(path: str, deployment: ResolvedDeployment) -> bool:
    if getattr(deployment, "product_surface", None) != "platform-admin-app":
        return False
    return (
        _path_has_prefix(path, "/realm")
        or _path_has_prefix(path, "/tenant")
        or _path_has_prefix(path, "/user")
    )


def _admin_resource_name_for_prefix(prefix: str, deployment: ResolvedDeployment) -> str:
    if getattr(deployment, "product_surface", None) == "platform-admin-app":
        platform_admin_names = {
            "/admin/realm": "realm",
            "/admin/tenant": "tenant",
            "/admin/identity": "user",
            "/admin/identities": "user",
        }
        if prefix in platform_admin_names:
            return platform_admin_names[prefix]
    return prefix.strip("/").lower()


def _disallowed_admin_resource_path(
    path: str,
    deployment: ResolvedDeployment,
    admin_path_prefixes: tuple[str, ...],
) -> bool:
    for prefix, group in _EXPLICIT_ADMIN_REST_PREFIXES.items():
        if _path_has_prefix(path, prefix):
            return not deployment.admin_rest_group_enabled(group)
    allowed_resources = {
        str(name).lower() for name in getattr(deployment, "allowed_admin_resources", ())
    }
    if not allowed_resources:
        return any(_path_has_prefix(path, prefix) for prefix in admin_path_prefixes)
    for prefix in admin_path_prefixes:
        if not _path_has_prefix(path, prefix):
            continue
        resource_name = _admin_resource_name_for_prefix(prefix, deployment)
        return resource_name not in allowed_resources
    return False


async def _resolve_admin_user_from_request(request: Any) -> Any:
    from tba_server_identity.admin_bootstrap import resolve_admin_user_from_request

    return await resolve_admin_user_from_request(request)


class AdminGate:
    """ASGI gate for generated local control-plane surfaces."""

    def __init__(
        self,
        app: Any,
        *,
        deployment: ResolvedDeployment,
        settings_obj: object | None = None,
        admin_path_prefixes: Iterable[str] = (),
        diagnostics_prefix: str = "/system",
    ) -> None:
        self.app = app
        self.deployment = deployment
        self.settings_obj = settings_obj
        self.admin_path_prefixes = tuple(dict.fromkeys(admin_path_prefixes))
        self.diagnostics_prefix = diagnostics_prefix
        self.enabled = _control_plane_enabled(deployment)
        self._verifier_salt = secrets.token_bytes(32)
        self._digest = _bootstrap_verifier(settings_obj, self.enabled, self._verifier_salt)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.app, name)

    def _requires_admin(self, path: str) -> bool:
        if not self.enabled:
            return False
        if self.deployment.flag_enabled(
            "surface_diagnostics_enabled"
        ) and _path_has_prefix(path, self.diagnostics_prefix):
            return True
        if self.deployment.flag_enabled("surface_admin_enabled"):
            return any(
                _path_has_prefix(path, prefix) for prefix in self.admin_path_prefixes
            )
        return False

    def _disabled_control_plane_path(self, path: str) -> bool:
        if path == "/rpc" or path.startswith("/rpc/") or path == "/openrpc.json":
            return True
        if _platform_admin_raw_table_path(path, self.deployment):
            return True
        if self.deployment.flag_enabled(
            "surface_admin_enabled"
        ) and _disallowed_admin_resource_path(
            path,
            self.deployment,
            self.admin_path_prefixes,
        ):
            return True
        if not self.deployment.flag_enabled(
            "surface_diagnostics_enabled"
        ) and _path_has_prefix(path, self.diagnostics_prefix):
            return True
        return False

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        scope["tba_auth_deployment"] = self.deployment
        scope["tba_auth_settings"] = self.settings_obj
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        if self._disabled_control_plane_path(path):
            status, headers, body = _json_response(404, {"detail": "Not Found"})
            await send(
                {"type": "http.response.start", "status": status, "headers": headers}
            )
            await send({"type": "http.response.body", "body": body})
            return

        if self._requires_admin(path):
            credential = _extract_credential(scope)
            authorized = False
            if (
                credential
                and self._digest
                and hmac.compare_digest(
                    await asyncio.to_thread(_derive_admin_verifier, credential, self._verifier_salt),
                    self._digest,
                )
            ):
                authorized = True
            if not authorized:
                request = _scope_request(scope)
                try:
                    authorized = (
                        await _resolve_admin_user_from_request(request) is not None
                    )
                except (
                    Exception
                ):  # pragma: no cover - fail closed on middleware auth errors
                    authorized = False
            if not authorized:
                if credential:
                    status, headers, body = _json_response(
                        403, {"error": "invalid_admin_api_key"}
                    )
                else:
                    status, headers, body = _json_response(
                        401, {"error": "missing_admin_api_key"}
                    )
                await send(
                    {
                        "type": "http.response.start",
                        "status": status,
                        "headers": headers,
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return

        await self.app(scope, receive, send)


class _ScopeRequest:
    def __init__(self, scope: dict[str, Any]) -> None:
        self.scope = scope
        self.state = type("State", (), {})()
        self.cookies = self._parse_cookies()

    def _parse_cookies(self) -> dict[str, str]:
        parsed: dict[str, str] = {}
        for key, value in self.scope.get("headers", []):
            if key.decode("latin-1").lower() != "cookie":
                continue
            raw = value.decode("latin-1")
            for chunk in raw.split(";"):
                if "=" not in chunk:
                    continue
                name, cookie_value = chunk.split("=", 1)
                parsed[name.strip()] = cookie_value.strip()
        return parsed


def _scope_request(scope: dict[str, Any]) -> Any:
    return _ScopeRequest(scope)


__all__ = [
    "ADMIN_API_KEY_ENV",
    "ADMIN_API_KEY_HEADER",
    "ADMIN_BEARER_SCHEME",
    "ADMIN_HEADER_SCHEME",
    "ADMIN_OPENAPI_SECURITY_DEPENDENCIES",
    "ADMIN_SECURITY_REQUIREMENT",
    "ADMIN_SECURITY_SCHEMES",
    "AdminGate",
]
