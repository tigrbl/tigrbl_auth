from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from tigrbl import TigrblApp

from tba_app_backend_core import build_app
from tba_app_backend_core.plugin import install as install_backend_plugin
from tba_auth.config.deployment import resolve_deployment
from tba_runtime_identity_storage.engine import dsn


def _settings(
    tmp_path,
    key: str = "test-admin-key",
    *,
    plugin_mode: str | None = None,
) -> SimpleNamespace:
    values = {"admin_api_key": key, "admin_api_key_dir": str(tmp_path)}
    if plugin_mode is not None:
        values["surface_plugin_mode"] = plugin_mode
    return SimpleNamespace(**values)


def test_admin_gate_canonical_package_owns_public_surface():
    canonical = importlib.import_module("tba_router_administration_gate")
    facade = importlib.import_module("tba_auth.security.admin_gate")

    assert facade is canonical
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("tba_server_identity.security.admin_gate")


@pytest.mark.asyncio
async def test_default_runtime_exposes_public_only_surface(tmp_path):
    deployment = resolve_deployment()
    app = build_app(_settings(tmp_path), deployment=deployment)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        discovery = await client.get("/.well-known/openid-configuration")
        tenant = await client.get("/tenant")
        rpc = await client.post(
            "/rpc",
            json={"jsonrpc": "2.0", "method": "CredentialApiKey.create", "params": {}, "id": 1},
        )
        diagnostics = await client.get("/system/healthz")
        openapi = (await client.get("/openapi.json")).json()

    assert deployment.plugin_mode == "public-only"
    assert discovery.status_code == 200
    assert tenant.status_code == 404
    assert rpc.status_code == 404
    assert diagnostics.status_code == 404
    assert not any(path.startswith("/system") for path in openapi["paths"])


@pytest.mark.asyncio
async def test_admin_enabled_runtime_requires_local_admin_key(tmp_path):
    deployment = resolve_deployment(product_surface="developer-app")
    app = build_app(_settings(tmp_path), deployment=deployment)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        missing = await client.get("/client")
        invalid = await client.get("/client", headers={"X-API-Key": "wrong"})
        rpc = await client.post(
            "/rpc",
            json={"jsonrpc": "2.0", "method": "CredentialApiKey.create", "params": {}, "id": 1},
            headers={"Authorization": "Bearer test-admin-key"},
        )

    assert missing.status_code == 401
    assert missing.json()["error"] == "missing_admin_api_key"
    assert invalid.status_code == 403
    assert invalid.json()["error"] == "invalid_admin_api_key"
    assert rpc.status_code == 404


@pytest.mark.asyncio
async def test_admin_enabled_plugin_requires_key_and_preserves_public_routes(tmp_path):
    settings_obj = _settings(tmp_path, plugin_mode="mixed")
    settings_obj.active_surface_sets = ("developer-app",)
    host = TigrblApp(
        title="plugin-host",
        version="test",
        openapi_url="/openapi.json",
        docs_url="/docs",
        engine=dsn,
    )
    app = install_backend_plugin(host, settings_obj)

    async with AsyncClient(
        transport=ASGITransport(app=host), base_url="http://test"
    ) as client:
        missing = await client.get("/client")
        invalid = await client.get("/client", headers={"X-API-Key": "wrong"})
        discovery = await client.get("/.well-known/openid-configuration")

    assert app is host
    assert missing.status_code == 401
    assert missing.json()["error"] == "missing_admin_api_key"
    assert invalid.status_code == 403
    assert invalid.json()["error"] == "invalid_admin_api_key"
    assert discovery.status_code == 200


@pytest.mark.asyncio
async def test_admin_enabled_runtime_defers_openapi_payload_to_upstream_app(tmp_path):
    deployment = resolve_deployment(plugin_mode="mixed")
    wrapped = build_app(_settings(tmp_path), deployment=deployment)
    inner = wrapped.app
    async with AsyncClient(transport=ASGITransport(app=wrapped), base_url="http://test") as wrapped_client:
        wrapped_openapi = (await wrapped_client.get("/openapi.json")).json()
    async with AsyncClient(transport=ASGITransport(app=inner), base_url="http://test") as inner_client:
        inner_openapi = (await inner_client.get("/openapi.json")).json()

    assert wrapped_openapi == inner_openapi


@pytest.mark.asyncio
async def test_admin_enabled_runtime_openapi_declares_tba_security_dependencies(tmp_path):
    deployment = resolve_deployment(plugin_mode="mixed")
    app = build_app(_settings(tmp_path), deployment=deployment)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        openapi = (await client.get("/openapi.json")).json()

    security_schemes = openapi["components"]["securitySchemes"]
    assert security_schemes["AdminApiKeyHeader"] == {"type": "apiKey", "in": "header", "name": "X-API-Key"}
    assert security_schemes["AdminBearer"] == {"type": "http", "scheme": "bearer"}
    assert "/tenant" in openapi["paths"]
    assert "security" not in openapi["paths"]["/.well-known/openid-configuration"]["get"]


@pytest.mark.asyncio
async def test_admin_key_is_verified_without_a_persisted_digest(tmp_path, monkeypatch):
    from tba_router_administration_gate import ADMIN_API_KEY_ENV, AdminGate

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    deployment = resolve_deployment(product_surface="developer-app")
    monkeypatch.setenv(ADMIN_API_KEY_ENV, "existing-configured-key")
    gate = AdminGate(
        inner, deployment=deployment, settings_obj=_settings(tmp_path),
        admin_path_prefixes=("/client",),
    )
    async with AsyncClient(transport=ASGITransport(app=gate), base_url="http://test") as client:
        for credential in (
            {"X-API-Key": "existing-configured-key"},
            {"Authorization": "Bearer existing-configured-key"},
        ):
            assert (await client.get("/client", headers=credential)).status_code == 204
        assert (await client.get("/client", headers={"X-API-Key": "test-admin-key"})).status_code == 403

    monkeypatch.delenv(ADMIN_API_KEY_ENV)
    AdminGate(inner, deployment=deployment, settings_obj=_settings(tmp_path, key=""))
    assert not list(tmp_path.iterdir())
