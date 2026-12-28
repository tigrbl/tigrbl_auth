from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tba_app_backend_core import build_app
from tba_auth.config.deployment import DEFAULT_VALUES, VALID_PROFILES, resolve_deployment
from tba_auth.crypto import hash_pw
from tba_auth.db import get_db as legacy_get_db
from tba_auth.tables import Tenant, User
from tba_runtime_identity_storage.resource_service import get_record
from tba_runtime_identity_storage.engine import get_db as tables_get_db
from tba_auth.tables.engine import get_db as engine_get_db


from tba_tests_identity.profile_operations import (
    _exercise_profile_operations,
)


pytestmark = pytest.mark.integration


def _profile_settings(profile: str, tmp_path) -> SimpleNamespace:
    values = dict(DEFAULT_VALUES)
    issuer = f"https://{profile}.example.test"
    values.update(
        deployment_profile=profile,
        issuer=issuer,
        protected_resource_identifier=f"{issuer}/resource",
        require_tls=False,
        admin_api_key="test-admin-key",
        admin_api_key_dir=str(tmp_path),
    )
    return SimpleNamespace(**values)


def _apply_runtime_settings(monkeypatch: pytest.MonkeyPatch, settings_obj: SimpleNamespace, deployment) -> None:
    from tba_auth.runtime_cfg import settings as runtime_settings

    for name, value in vars(settings_obj).items():
        if hasattr(runtime_settings, name):
            monkeypatch.setattr(runtime_settings, name, value)
    for name, value in deployment.flags.items():
        if hasattr(runtime_settings, name):
            monkeypatch.setattr(runtime_settings, name, value)


def _override_db(app: object, session: AsyncSession) -> None:
    def _dependency_override():
        return session

    app.router.dependency_overrides[legacy_get_db] = _dependency_override
    app.dependency_overrides[legacy_get_db] = _dependency_override
    app.router.dependency_overrides[tables_get_db] = _dependency_override
    app.dependency_overrides[tables_get_db] = _dependency_override
    app.router.dependency_overrides[engine_get_db] = _dependency_override
    app.dependency_overrides[engine_get_db] = _dependency_override


@asynccontextmanager
async def _profile_client(
    profile: str,
    tmp_path,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    *,
    present_client_certificate: bool = True,
):
    settings_obj = _profile_settings(profile, tmp_path)
    deployment = resolve_deployment(settings_obj, profile=profile, plugin_mode="public-only")
    _apply_runtime_settings(monkeypatch, settings_obj, deployment)
    app = build_app(settings_obj, deployment=deployment)
    _override_db(app, db_session)

    async def transport_app(scope, receive, send):
        if present_client_certificate and deployment.flag_enabled("enable_rfc8705"):
            # Model a certificate authenticated by the TLS terminator.
            scope = {**scope, "client_cert_sha256": "a" * 43}
        await app(scope, receive, send)

    async with AsyncClient(transport=ASGITransport(app=transport_app), base_url=deployment.issuer) as client:
        yield client, deployment


def _documented_operations(openapi: dict) -> set[tuple[str, str]]:
    operations: set[tuple[str, str]] = set()
    for path, path_item in openapi.get("paths", {}).items():
        for method, operation in path_item.items():
            if isinstance(operation, dict):
                operations.add((method.lower(), path))
    return operations


async def _create_tenant(db_session: AsyncSession, label: str) -> Tenant:
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        slug=f"{label}-{suffix}",
        name=f"{label.title()} Tenant",
        email=f"{label}-{suffix}@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()
    return tenant


async def _seed_user(db_session: AsyncSession, tenant: Tenant, username: str, password: str) -> None:
    user = User(
        tenant_id=tenant.id,
        username=username,
        email=f"{username}@example.com",
        password_hash=hash_pw(password),
        is_admin=True,
    )
    db_session.add(user)
    await db_session.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("profile", VALID_PROFILES)
async def test_profile_openapi_includes_all_active_contract_routes(
    profile: str,
    tmp_path,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _profile_client(profile, tmp_path, db_session, monkeypatch) as (client, deployment):
        response = await client.get("/openapi.json")

    assert response.status_code == HTTPStatus.OK, response.text
    payload = response.json()
    paths = set(payload.get("paths", {}))
    assert paths == set(deployment.active_contract_routes)


@pytest.mark.asyncio
@pytest.mark.parametrize("profile", VALID_PROFILES)
async def test_profile_documented_endpoints_behave_as_expected(
    profile: str,
    tmp_path,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant = await _create_tenant(db_session, f"profile-{profile}")
    assert await asyncio.to_thread(get_record, Path.cwd(), "tenant", tenant.slug) is None
    username = f"{profile}-user"
    password = "TestPassword123!"
    await _seed_user(db_session, tenant, username, password)

    async with _profile_client(profile, tmp_path, db_session, monkeypatch) as (client, deployment):
        openapi = (await client.get("/openapi.json")).json()
        documented_operations = _documented_operations(openapi)
        await _exercise_profile_operations(
            client,
            deployment,
            documented_operations,
            tenant,
            username,
            password,
        )


@pytest.mark.asyncio
async def test_fapi_login_requires_trusted_client_certificate(
    tmp_path,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant = await _create_tenant(db_session, "mtls-login")
    username, password = "mtls-user", "TestPassword123!"
    await _seed_user(db_session, tenant, username, password)
    async with _profile_client(
        "fapi2-security", tmp_path, db_session, monkeypatch, present_client_certificate=False
    ) as (client, _):
        response = await client.post(
            "/login",
            headers={"X-Client-Cert-SHA256": "a" * 43},
            json={"identifier": username, "password": password},
        )
        assert response.status_code == HTTPStatus.UNAUTHORIZED, response.text
        assert response.json()["detail"] == "client certificate required"
        assert "sid" not in response.cookies
        assert "access_token" not in response.json()


@pytest.mark.asyncio
async def test_hardening_mounts_and_executes_rfc9126_par_carrier(
    tmp_path,
    db_session,
    monkeypatch,
) -> None:
    async with _profile_client(
        "hardening",
        tmp_path,
        db_session,
        monkeypatch,
    ) as (client, deployment):
        openapi = (await client.get("/openapi.json")).json()
        response = await client.post("/par", data={})

    assert deployment.flag_enabled("enable_rfc9126")
    assert "/par" in openapi["paths"]
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "client_id parameter required" in response.text
