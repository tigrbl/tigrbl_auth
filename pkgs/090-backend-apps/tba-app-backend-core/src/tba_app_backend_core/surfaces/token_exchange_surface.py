"""Runtime composition for the RFC 8693 token-exchange carrier."""

from tigrbl import TigrblApp
from tba_router_oauth_token_exchange import (
    build_token_exchange_router,
    include_token_exchange_endpoint as include_token_exchange_carrier,
)
from tba_runtime_identity.settings import settings
from tba_runtime_identity_storage.engine import get_db

from tba_server_identity.token_exchange_runtime import token_exchange


router = build_token_exchange_router(
    token_exchange_request=token_exchange,
    get_db=get_db,
)
api = router


def include_token_exchange_endpoint(app: TigrblApp) -> None:
    include_token_exchange_carrier(
        app,
        router,
        enabled=bool(settings.enable_rfc8693),
    )


include_rfc8693 = include_token_exchange_endpoint


__all__ = [
    "api",
    "include_rfc8693",
    "include_token_exchange_endpoint",
    "router",
    "token_exchange",
]
