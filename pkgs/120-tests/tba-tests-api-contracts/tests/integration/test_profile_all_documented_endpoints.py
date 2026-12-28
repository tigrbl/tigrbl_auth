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


async def _register_client(client: AsyncClient, tenant: Tenant, deployment) -> dict:
    payload = {
        "tenant_slug": tenant.slug,
        "redirect_uris": [f"https://{deployment.profile}.example.test/callback"],
        "client_name": f"{deployment.profile} integration client",
    }
    if deployment.profile == "fapi2-security":
        payload.update(
            token_endpoint_auth_method="private_key_jwt",
            token_endpoint_auth_signing_alg="EdDSA",
            jwks_uri="https://client.example.test/jwks.json",
        )
    response = await client.post(
        "/register",
        json=payload,
    )
    assert response.status_code == HTTPStatus.OK, response.text
    payload = response.json()
    assert payload["client_id"]
    assert payload["registration_access_token"]
    return payload


async def _exercise_profile_operations(
    client: AsyncClient,
    deployment,
    documented_operations: set[tuple[str, str]],
    tenant: Tenant,
    username: str,
    password: str,
) -> None:
    observed: set[tuple[str, str]] = set()
    registration: dict | None = None
    account_headers: dict[str, str] = {}

    if ("get", "/standards") in documented_operations:
        response = await client.get("/standards")
        observed.add(("get", "/standards"))
        assert response.status_code == HTTPStatus.OK, response.text
        assert response.json()["standards"]

    for path, expected in (
        ("/login/password-change", HTTPStatus.UNPROCESSABLE_ENTITY),
        ("/attestations/appraise", HTTPStatus.BAD_REQUEST),
        ("/presentation/verify", HTTPStatus.BAD_REQUEST),
        ("/security-events/receive", HTTPStatus.BAD_REQUEST),
    ):
        if ("post", path) in documented_operations:
            response = await client.post(path, json={})
            observed.add(("post", path))
            assert response.status_code == expected, response.text
            assert response.json()["detail"]

    # These profiles have no installed advanced protocol components.
    for path, component in (
        ("/access/v1/evaluation", "authzen"),
        ("/credential", "oid4vci"),
        ("/gnap/tx", "gnap"),
    ):
        if ("post", path) in documented_operations:
            response = await client.post(path, json={})
            observed.add(("post", path))
            assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE, response.text
            assert response.json()["detail"] == f"{component} protocol component is not configured"

    for discovery_path, required_field in (
        ("/.well-known/openid-configuration", "issuer"),
        ("/.well-known/oauth-authorization-server", "issuer"),
        ("/.well-known/oauth-protected-resource", "resource"),
        ("/.well-known/jwks.json", "keys"),
    ):
        operation = ("get", discovery_path)
        if operation not in documented_operations:
            continue
        response = await client.get(discovery_path)
        observed.add(operation)
        assert response.status_code == HTTPStatus.OK, response.text
        payload = response.json()
        assert required_field in payload
        if required_field == "issuer":
            assert payload["issuer"] == deployment.issuer

    tenant_discovery_path = f"/tenants/{tenant.slug}/.well-known/openid-configuration"
    operation = ("get", "/tenants/{tenant_slug}/.well-known/openid-configuration")
    if operation in documented_operations:
        response = await client.get(tenant_discovery_path)
        observed.add(operation)
        assert response.status_code == HTTPStatus.OK, response.text
        payload = response.json()
        assert payload["issuer"] == f"{deployment.issuer}/tenants/{tenant.slug}"
        assert payload["tba_auth_subject_namespace"] == f"{tenant.slug}:subjects"

    tenant_jwks_path = f"/tenants/{tenant.slug}/.well-known/jwks.json"
    operation = ("get", "/tenants/{tenant_slug}/.well-known/jwks.json")
    if operation in documented_operations:
        response = await client.get(tenant_jwks_path)
        observed.add(operation)
        assert response.status_code == HTTPStatus.OK, response.text
        assert "keys" in response.json()

    if ("post", "/login") in documented_operations:
        response = await client.post(
            "/login",
            json={"identifier": username, "password": password},
        )
        observed.add(("post", "/login"))
        assert response.status_code == HTTPStatus.OK, response.text
        access_token = response.json().get("access_token")
        if deployment.flag_enabled("enable_rfc8705"):
            from tba_auth.jwtoken import JWTCoder

            coder = await JWTCoder.async_default()
            claims = await coder.async_decode(
                access_token, cert_thumbprint="a" * 43, verify_revocation=False
            )
            assert claims["cnf"]["x5t#S256"] == "a" * 43
        if access_token:
            account_headers = {"Authorization": f"Bearer {access_token}"}

    if ("get", "/authorize") in documented_operations:
        response = await client.get("/authorize")
        observed.add(("get", "/authorize"))
        assert response.status_code == HTTPStatus.BAD_REQUEST, response.text
        assert "error" in str(response.json().get("detail"))

    if ("post", "/token") in documented_operations:
        response = await client.post("/token", data={})
        observed.add(("post", "/token"))
        assert response.status_code in {HTTPStatus.BAD_REQUEST, HTTPStatus.UNAUTHORIZED}, response.text

    if ("post", "/register") in documented_operations:
        registration = await _register_client(client, tenant, deployment)
        observed.add(("post", "/register"))

    if registration is not None:
        client_id = registration["client_id"]
        headers = {"Authorization": f"Bearer {registration['registration_access_token']}"}

        if ("get", "/register/{client_id}") in documented_operations:
            response = await client.get(f"/register/{client_id}", headers=headers)
            observed.add(("get", "/register/{client_id}"))
            assert response.status_code == HTTPStatus.OK, response.text
            assert response.json()["client_id"] == client_id

        if ("put", "/register/{client_id}") in documented_operations:
            response = await client.put(
                f"/register/{client_id}",
                headers=headers,
                json={"client_name": f"{deployment.profile} updated client"},
            )
            observed.add(("put", "/register/{client_id}"))
            assert response.status_code == HTTPStatus.OK, response.text
            assert response.json()["client_name"] == f"{deployment.profile} updated client"

        if ("delete", "/register/{client_id}") in documented_operations:
            response = await client.delete(f"/register/{client_id}", headers=headers)
            observed.add(("delete", "/register/{client_id}"))
            assert response.status_code == HTTPStatus.OK, response.text

    if ("post", "/revoke") in documented_operations:
        response = await client.post("/revoke", data={"token": f"{deployment.profile}-token"})
        observed.add(("post", "/revoke"))
        assert response.status_code == HTTPStatus.UNAUTHORIZED, response.text

    if ("get", "/userinfo") in documented_operations:
        response = await client.get("/userinfo")
        observed.add(("get", "/userinfo"))
        assert response.status_code == HTTPStatus.UNAUTHORIZED, response.text

    if ("post", "/introspect") in documented_operations:
        response = await client.post("/introspect", data={"token": "unknown-token"})
        observed.add(("post", "/introspect"))
        assert response.status_code in {HTTPStatus.OK, HTTPStatus.UNAUTHORIZED}, response.text
        if response.status_code == HTTPStatus.OK:
            assert response.json() == {"active": False}

    if ("post", "/device_authorization") in documented_operations:
        response = await client.post("/device_authorization", data={})
        observed.add(("post", "/device_authorization"))
        assert response.status_code in {
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.UNPROCESSABLE_ENTITY,
        }, response.text

    if ("post", "/par") in documented_operations:
        response = await client.post("/par", data={})
        observed.add(("post", "/par"))
        assert response.status_code in {
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.UNPROCESSABLE_ENTITY,
        }, response.text

    if ("post", "/token/exchange") in documented_operations:
        response = await client.post("/token/exchange", data={})
        observed.add(("post", "/token/exchange"))
        assert response.status_code in {
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.UNPROCESSABLE_ENTITY,
        }, response.text

    if ("get", "/logout") in documented_operations:
        response = await client.get("/logout")
        observed.add(("get", "/logout"))
        assert response.status_code == HTTPStatus.OK, response.text

    if ("post", "/logout") in documented_operations:
        response = await client.post("/logout")
        observed.add(("post", "/logout"))
        assert response.status_code == HTTPStatus.OK, response.text

    realm_discovery_path = "/realms/default/.well-known/openid-configuration"
    operation = ("get", "/realms/{realm_slug}/.well-known/openid-configuration")
    if operation in documented_operations:
        response = await client.get(realm_discovery_path)
        observed.add(operation)
        assert response.status_code == HTTPStatus.OK, response.text
        assert response.json()["issuer"] == f"{deployment.issuer}/realms/default"

    realm_jwks_path = "/realms/default/.well-known/jwks.json"
    operation = ("get", "/realms/{realm_slug}/.well-known/jwks.json")
    if operation in documented_operations:
        response = await client.get(realm_jwks_path)
        observed.add(operation)
        assert response.status_code == HTTPStatus.OK, response.text
        assert "keys" in response.json()

    if ("get", "/account/profile") in documented_operations:
        response = await client.get("/account/profile", headers=account_headers)
        observed.add(("get", "/account/profile"))
        assert response.status_code == HTTPStatus.OK, response.text
        assert response.json()["username"] == username

    if ("patch", "/account/profile") in documented_operations:
        response = await client.patch("/account/profile", json={}, headers=account_headers)
        observed.add(("patch", "/account/profile"))
        assert response.status_code == HTTPStatus.OK, response.text

    if ("get", "/account/sessions") in documented_operations:
        response = await client.get("/account/sessions", headers=account_headers)
        observed.add(("get", "/account/sessions"))
        assert response.status_code == HTTPStatus.OK, response.text
        assert isinstance(response.json(), list)

    missing_uuid = str(uuid4())
    if ("delete", "/account/sessions/{session_id}") in documented_operations:
        response = await client.delete(f"/account/sessions/{missing_uuid}", headers=account_headers)
        observed.add(("delete", "/account/sessions/{session_id}"))
        assert response.status_code == HTTPStatus.NOT_FOUND, response.text

    if ("get", "/account/consents") in documented_operations:
        response = await client.get("/account/consents", headers=account_headers)
        observed.add(("get", "/account/consents"))
        assert response.status_code == HTTPStatus.OK, response.text
        assert isinstance(response.json(), list)

    if ("delete", "/account/consents/{consent_id}") in documented_operations:
        response = await client.delete(f"/account/consents/{missing_uuid}", headers=account_headers)
        observed.add(("delete", "/account/consents/{consent_id}"))
        assert response.status_code == HTTPStatus.NOT_FOUND, response.text

    if ("get", "/account/authorized-apps") in documented_operations:
        response = await client.get("/account/authorized-apps", headers=account_headers)
        observed.add(("get", "/account/authorized-apps"))
        assert response.status_code == HTTPStatus.OK, response.text
        assert isinstance(response.json(), list)

    if ("delete", "/account/authorized-apps/{client_id}") in documented_operations:
        response = await client.delete(f"/account/authorized-apps/{missing_uuid}", headers=account_headers)
        observed.add(("delete", "/account/authorized-apps/{client_id}"))
        assert response.status_code == HTTPStatus.NOT_FOUND, response.text

    if ("post", "/account/password/change") in documented_operations:
        response = await client.post(
            "/account/password/change",
            json={"current_password": "wrong-password", "new_password": "NewPassword123!"},
            headers=account_headers,
        )
        observed.add(("post", "/account/password/change"))
        assert response.status_code == HTTPStatus.BAD_REQUEST, response.text

    assert observed == documented_operations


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
