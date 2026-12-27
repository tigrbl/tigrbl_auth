"""Runtime composition for the RFC 7009 HTTP carrier."""

from __future__ import annotations

from collections.abc import Mapping

from tigrbl import Request, TigrblApp
from tigrbl.engine import HybridSession as AsyncSession
from tba_router_oauth_revocation import (
    build_revocation_router,
    include_revocation_endpoint as include_http_revocation_endpoint,
)
from tba_protocol_oauth.standards.oauth_security_bcp import runtime_security_profile
from tba_protocol_oauth.standards.revocation import CANONICAL_REVOCATION_PATH
from tba_runtime_identity.deployment import deployment_from_request
from tba_runtime_identity.settings import settings
from tba_runtime_identity_storage.engine import get_db
from tba_runtime_identity_storage.token_persistence import get_token_record_async

from tba_server_identity.security.token_revocation import (
    build_rfc7009_revocation_service,
)

from .introspection_surface import _authenticate_oauth_client, _require_transport


def _service_for_request(request: Request):
    return build_rfc7009_revocation_service(settings)


async def authorize_revocation_caller(
    request: Request,
    form_data: Mapping[str, object],
    db: AsyncSession,
) -> bool:
    policy = runtime_security_profile(deployment_from_request(request, settings))
    client_id = await _authenticate_oauth_client(
        request,
        form_data,
        db,
        endpoint_path=CANONICAL_REVOCATION_PATH,
        allowed_auth_methods=set(policy.allowed_client_auth_methods),
    )
    token = str(form_data.get("token") or "").strip()
    token_record = await get_token_record_async(token)
    if token_record is None:
        return False
    owner_client_id = str(getattr(token_record, "client_id", None) or "")
    return bool(owner_client_id) and owner_client_id == client_id


router = build_revocation_router(
    service_for_request=_service_for_request,
    authorize_caller=authorize_revocation_caller,
    require_transport=_require_transport,
    get_db=get_db,
)


def include_revocation_endpoint(app: TigrblApp) -> None:
    include_http_revocation_endpoint(
        app,
        router,
        enabled=bool(settings.enable_rfc7009),
    )


include_rfc7009 = include_revocation_endpoint


__all__ = [
    "authorize_revocation_caller",
    "include_revocation_endpoint",
    "include_rfc7009",
    "router",
]
