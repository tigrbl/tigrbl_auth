from __future__ import annotations

from http import HTTPStatus as status
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from tigrbl import TigrblApp
from tigrbl.runtime.status import HTTPException
from tba_router_oauth_revocation.binding import (
    _request_form_data,
    build_revocation_router,
)
from tba_protocol_oauth.standards.revocation import (
    RFC7009RevocationService,
)
from tba_capability_token_revocation import TokenRevocationCapability


@pytest.mark.asyncio
async def test_revocation_binding_materializes_urlencoded_form_data() -> None:
    request = SimpleNamespace(
        body=b"token=opaque-token&token_type_hint=access_token"
    )

    assert await _request_form_data(request) == {
        "token": "opaque-token",
        "token_type_hint": "access_token",
    }


def test_revocation_binding_builds_post_revoke_carrier() -> None:
    service = RFC7009RevocationService(
        TokenRevocationCapability(lambda token, hint, reason: "digest")
    )
    router = build_revocation_router(
        service_for_request=lambda request: service,
        authorize_caller=lambda request, form, db: True,
        require_transport=lambda request: None,
        get_db=lambda: object(),
    )

    route = next(
        item for item in router.routes if getattr(item, "path", None) == "/revoke"
    )
    assert "POST" in route.methods


def _router_with_authorization(
    authorization: bool | HTTPException,
    calls: list[tuple[str, str | None, str]],
):
    def revoke(token: str, hint: str | None, reason: str) -> str:
        calls.append((token, hint, reason))
        return "digest"

    async def authorize(request, form, db):
        if isinstance(authorization, HTTPException):
            raise authorization
        return authorization

    service = RFC7009RevocationService(TokenRevocationCapability(revoke))
    return build_revocation_router(
        service_for_request=lambda request: service,
        authorize_caller=authorize,
        require_transport=lambda request: None,
        get_db=lambda: object(),
    )


@pytest.mark.asyncio
async def test_revocation_binding_rejects_unauthenticated_caller() -> None:
    calls: list[tuple[str, str | None, str]] = []
    app = TigrblApp()
    app.include_router(
        _router_with_authorization(
            HTTPException(status.UNAUTHORIZED, "invalid_client"),
            calls,
        )
    )

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post("/revoke", data={"token": "victim-token"})

    assert response.status_code == status.UNAUTHORIZED
    assert calls == []


@pytest.mark.asyncio
async def test_revocation_binding_hides_unowned_token_without_mutation() -> None:
    calls: list[tuple[str, str | None, str]] = []
    app = TigrblApp()
    app.include_router(_router_with_authorization(False, calls))

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post("/revoke", data={"token": "victim-token"})

    assert response.status_code == status.OK
    assert response.json() == {"revoked": True}
    assert calls == []


@pytest.mark.asyncio
async def test_revocation_binding_revokes_issuing_client_token() -> None:
    calls: list[tuple[str, str | None, str]] = []
    app = TigrblApp()
    app.include_router(_router_with_authorization(True, calls))

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post(
            "/revoke",
            data={"token": "owned-token", "token_type_hint": "access_token"},
        )

    assert response.status_code == status.OK
    assert response.json() == {"revoked": True}
    assert calls == [
        ("owned-token", "access_token", "revoked_via_endpoint"),
    ]
