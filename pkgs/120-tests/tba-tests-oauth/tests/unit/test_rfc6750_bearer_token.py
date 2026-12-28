# noqa: E501
"""Tests for OAuth 2.0 Bearer Token Usage compliance with RFC 6750.

The full RFC 6750 specification text is stored in the specs directory to ensure the tests
validate the stated requirements.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from pathlib import Path

import pytest
from tigrbl import Request, TigrblApp
from tigrbl.security import Depends
from http import HTTPStatus as status
from httpx import ASGITransport, AsyncClient

from tba_server_identity.security.security_deps import get_current_principal, get_db
from tba_auth.runtime_cfg import settings


async def _protected(request: Request, db=Depends(get_db)):
    await get_current_principal(
        request,
        authorization=request.headers.get("Authorization", ""),
        api_key=request.headers.get("x-api-key"),
        dpop=request.headers.get("DPoP"),
        db=db,
    )
    return {"ok": True}


@pytest.mark.unit
@pytest.mark.asyncio
async def test_www_authenticate_header_on_missing_token():
    """RFC 6750 §3: Resource server MUST include WWW-Authenticate response header field."""
    app = TigrblApp()

    app.get("/protected")(_protected)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/protected")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
    assert resp.headers["WWW-Authenticate"].startswith("Bearer")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_lowercase_bearer_scheme():
    """RFC 6750 §2.1: Authorization scheme name is case-insensitive."""
    app = TigrblApp()

    app.get("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    mock_user = MagicMock()
    with patch(
        "tba_server_identity.security.security_deps._user_from_jwt",
        AsyncMock(return_value=mock_user),
    ):
        with patch(
            "tba_server_identity.security.security_deps._jwt_coder"
        ) as mock_coder:
            mock_coder.async_decode = AsyncMock(return_value={"sub": str(mock_user.id)})
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get(
                    "/protected", headers={"Authorization": "bearer token"}
                )
    assert resp.status_code == status.HTTP_200_OK


@pytest.mark.unit
@pytest.mark.asyncio
async def test_rfc6750_disabled_rejects_header():
    """RFC 6750: Bearer tokens are ignored when feature disabled."""
    app = TigrblApp()

    app.get("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch.object(settings, "enable_rfc6750", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(
                "/protected", headers={"Authorization": "Bearer token"}
            )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.unit
@pytest.mark.asyncio
async def test_access_token_query_parameter_enabled():
    """RFC 6750 §2.3: Access token may be provided as URI query parameter."""
    app = TigrblApp()

    app.get("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    mock_user = MagicMock()
    with patch.object(settings, "enable_rfc6750_query", True):
        with patch(
            "tba_server_identity.security.security_deps._user_from_jwt",
            AsyncMock(return_value=mock_user),
        ):
            with patch(
                "tba_server_identity.security.security_deps._jwt_coder"
            ) as mock_coder:
                mock_coder.async_decode = AsyncMock(
                    return_value={"sub": str(mock_user.id)}
                )
                transport = ASGITransport(app=app)
                async with AsyncClient(
                    transport=transport, base_url="http://test"
                ) as client:
                    resp = await client.get("/protected?access_token=token")
    assert resp.status_code == status.HTTP_200_OK


@pytest.mark.unit
@pytest.mark.asyncio
async def test_access_token_query_parameter_disabled():
    """RFC 6750 §2.3: Query parameter rejected when feature disabled."""
    app = TigrblApp()

    app.get("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch.object(settings, "enable_rfc6750_query", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/protected?access_token=token")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.unit
@pytest.mark.asyncio
async def test_access_token_form_body_enabled():
    """RFC 6750 §2.2: Access token may be provided in the request body."""
    app = TigrblApp()

    app.post("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    mock_user = MagicMock()
    with patch.object(settings, "enable_rfc6750_form", True):
        with patch(
            "tba_server_identity.security.security_deps._user_from_jwt",
            AsyncMock(return_value=mock_user),
        ):
            with patch(
                "tba_server_identity.security.security_deps._jwt_coder"
            ) as mock_coder:
                mock_coder.async_decode = AsyncMock(
                    return_value={"sub": str(mock_user.id)}
                )
                transport = ASGITransport(app=app)
                async with AsyncClient(
                    transport=transport, base_url="http://test"
                ) as client:
                    resp = await client.post(
                        "/protected",
                        data={"access_token": "token"},
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                    )
    assert resp.status_code == status.HTTP_200_OK


@pytest.mark.unit
@pytest.mark.asyncio
async def test_access_token_form_body_disabled():
    """RFC 6750 §2.2: Form body token rejected when feature disabled."""
    app = TigrblApp()

    app.post("/protected")(_protected)

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db

    with patch.object(settings, "enable_rfc6750_form", False):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/protected",
                data={"access_token": "token"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


RFC6750_SPEC = (Path(__file__).resolve().parents[1] / "specs" / "rfc6750.txt").read_text(encoding="utf-8")
