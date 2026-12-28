"""Tests for RFC 7591 dynamic client registration via HTTP server."""

import httpx
import pytest
import pytest_asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from tba_auth import rfc7591
from tba_app_backend_core.surfaces.client_registration_surface import router
from tigrbl import TigrblApp
from tba_runtime_identity_storage.engine import get_db
import tba_app_backend_core.surfaces.client_registration_surface as registration_surface


@pytest_asyncio.fixture()
async def registration_client(db_session, monkeypatch):
    deployment = SimpleNamespace(
        issuer="https://test",
        protected_resource_identifier="https://test/resource",
        profile="production",
        flags={"require_tls": True},
        flag_enabled=lambda name: name in {"enable_rfc7591", "enable_rfc7592"},
    )
    monkeypatch.setattr(registration_surface, "_deployment", lambda request: deployment)
    tenant = await registration_surface._resolve_registration_tenant(
        db=db_session,
        tenant_slug="public",
    )
    principal = SimpleNamespace(
        tenant_id=tenant.id,
        is_admin=True,
        is_superuser=False,
    )
    app = TigrblApp()
    app.include_router(router)
    app.router.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr(
        registration_surface, "resolve_current_principal", AsyncMock(return_value=principal)
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://test"
    ) as client:
        yield client


def test_rfc7591_spec_url() -> None:
    """Module exports the specification URL."""
    assert rfc7591.RFC7591_SPEC_URL.endswith("7591")


@pytest.mark.asyncio
async def test_register_client_via_server(registration_client):
    """A tenant administrator can register through the running server."""
    resp = await registration_client.post(
        "/register",
        json={
            "tenant_slug": "public",
            "redirect_uris": ["https://a.example/cb"],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["client_id"]
    assert resp.json()["scope"] == "email openid profile"


@pytest.mark.asyncio
async def test_registration_persists_narrow_scope_ceiling(registration_client):
    resp = await registration_client.post(
        "/register",
        json={
            "tenant_slug": "public",
            "redirect_uris": ["https://scoped.example/cb"],
            "scope": "openid email",
        },
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["scope"] == "email openid"


@pytest.mark.asyncio
async def test_registration_rejects_unsupported_scopes(registration_client):
    resp = await registration_client.post(
        "/register",
        json={
            "tenant_slug": "public",
            "redirect_uris": ["https://overbroad.example/cb"],
            "scope": "openid address phone",
        },
    )

    assert resp.status_code == 400
    assert "invalid_client_metadata" in resp.text


@pytest.mark.asyncio
async def test_register_client_requires_authentication(db_session, monkeypatch):
    deployment = SimpleNamespace(
        issuer="https://test",
        protected_resource_identifier="https://test/resource",
        profile="production",
        flags={"require_tls": True},
        flag_enabled=lambda name: name in {"enable_rfc7591", "enable_rfc7592"},
    )
    monkeypatch.setattr(registration_surface, "_deployment", lambda request: deployment)
    app = TigrblApp()
    app.include_router(router)
    app.router.dependency_overrides[get_db] = lambda: db_session
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="https://test",
    ) as client:
        response = await client.post(
            "/register",
            json={
                "tenant_slug": "public",
                "redirect_uris": ["https://a.example/cb"],
            },
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_register_client_commits_the_request_scoped_transaction(
    monkeypatch,
):
    """A successful registration survives beyond its request transaction."""
    deployment = SimpleNamespace(
        issuer="https://test",
        protected_resource_identifier="https://test/resource",
        profile="production",
        flags={"require_tls": True},
        flag_enabled=lambda name: name in {"enable_rfc7591", "enable_rfc7592"},
    )
    tenant = SimpleNamespace(
        id="2a0fc946-1109-4488-97e9-5f79bf642bb2",
        slug="public",
    )
    service = SimpleNamespace(register=AsyncMock(return_value=object()))
    db = SimpleNamespace(commit=AsyncMock())
    monkeypatch.setattr(registration_surface, "_deployment", lambda request: deployment)
    monkeypatch.setattr(
        registration_surface,
        "_authorized_registration_tenant",
        AsyncMock(return_value=tenant),
    )
    monkeypatch.setattr(
        registration_surface,
        "_validated_registration_payload",
        AsyncMock(return_value=(tenant, {})),
    )
    monkeypatch.setattr(
        registration_surface,
        "runtime_security_profile",
        lambda deployment: SimpleNamespace(
            fapi_mode=False,
            allowed_client_auth_methods=(),
        ),
    )
    monkeypatch.setattr(
        registration_surface,
        "_rfc7591_service",
        lambda request, db: service,
    )
    monkeypatch.setattr(
        registration_surface,
        "_registration_response",
        lambda record, **kwargs: {"client_id": "registered"},
    )

    response = await registration_surface.register_client(
        SimpleNamespace(),
        db,
        registration_surface.DynamicClientRegistrationIn(
            tenant_slug="public",
            redirect_uris=["https://persist.example/cb"],
        ),
        SimpleNamespace(tenant_id=tenant.id, is_admin=True),
    )

    assert response == {"client_id": "registered"}
    db.commit.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_register_client_requires_tenant_administrator(monkeypatch):
    deployment = SimpleNamespace(
        flag_enabled=lambda name: name == "enable_rfc7591",
    )
    service = SimpleNamespace(register=AsyncMock())
    monkeypatch.setattr(registration_surface, "_deployment", lambda request: deployment)
    monkeypatch.setattr(
        registration_surface,
        "_rfc7591_service",
        lambda request, db: service,
    )

    with pytest.raises(registration_surface.HTTPException) as excinfo:
        await registration_surface.register_client(
            SimpleNamespace(),
            SimpleNamespace(),
            registration_surface.DynamicClientRegistrationIn(
                tenant_slug="tenant-a",
                redirect_uris=["https://client.example/cb"],
            ),
            SimpleNamespace(
                tenant_id="2a0fc946-1109-4488-97e9-5f79bf642bb2",
                is_admin=False,
                is_superuser=False,
            ),
        )

    assert excinfo.value.status_code == 403
    service.register.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_client_rejects_cross_tenant_slug(monkeypatch):
    tenant = SimpleNamespace(
        id="2a0fc946-1109-4488-97e9-5f79bf642bb2",
        slug="tenant-a",
    )
    principal = SimpleNamespace(
        tenant_id=tenant.id,
        is_admin=True,
        is_superuser=False,
    )
    deployment = SimpleNamespace(
        issuer="https://test",
        protected_resource_identifier="https://test/resource",
        profile="production",
        flags={"require_tls": True},
        flag_enabled=lambda name: name in {"enable_rfc7591", "enable_rfc7592"},
    )
    service = SimpleNamespace(register=AsyncMock())
    monkeypatch.setattr(registration_surface, "_deployment", lambda request: deployment)
    monkeypatch.setattr(
        registration_surface,
        "read_record",
        AsyncMock(return_value=tenant),
    )
    monkeypatch.setattr(
        registration_surface,
        "runtime_security_profile",
        lambda deployment: SimpleNamespace(),
    )
    monkeypatch.setattr(
        registration_surface,
        "_rfc7591_service",
        lambda request, db: service,
    )

    with pytest.raises(registration_surface.HTTPException) as excinfo:
        await registration_surface.register_client(
            SimpleNamespace(),
            SimpleNamespace(),
            registration_surface.DynamicClientRegistrationIn(
                tenant_slug="tenant-b",
                redirect_uris=["https://other.example/cb"],
            ),
            principal,
        )

    assert excinfo.value.status_code == 403
    service.register.assert_not_awaited()

@pytest.mark.asyncio
async def test_registration_management_lifecycle_via_http_carrier(
    registration_client,
):
    created_response = await registration_client.post(
        "/register",
        json={
            "tenant_slug": "public",
            "redirect_uris": ["https://a.example/cb"],
            "client_name": "Original",
        },
    )
    assert created_response.status_code == 200, created_response.text
    created = created_response.json()
    client_id = created["client_id"]
    token = created["registration_access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    fetched = await registration_client.get(
        f"/register/{client_id}",
        headers=headers,
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["client_name"] == "Original"
    assert "client_secret" not in fetched.json()

    updated = await registration_client.put(
        f"/register/{client_id}",
        headers=headers,
        json={
            "client_name": "Changed",
            "redirect_uris": ["https://b.example/cb"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["client_name"] == "Changed"
    assert updated.json()["redirect_uris"] == ["https://b.example/cb"]

    invalid = await registration_client.get(
        f"/register/{client_id}",
        headers={"Authorization": "Bearer invalid"},
    )
    assert invalid.status_code == 401

    deleted = await registration_client.delete(
        f"/register/{client_id}",
        headers=headers,
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"status": "deleted", "client_id": client_id}

    after_delete = await registration_client.get(
        f"/register/{client_id}",
        headers=headers,
    )
    assert after_delete.status_code == 404
