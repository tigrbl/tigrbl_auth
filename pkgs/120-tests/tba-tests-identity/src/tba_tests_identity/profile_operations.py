"""Exercise every documented endpoint in a deployment profile."""

from __future__ import annotations

from http import HTTPStatus
from uuid import uuid4

from httpx import AsyncClient

from tba_storage_core.tables import Tenant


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
            from tba_provider_identity_jose.jwt_coder import JWTCoder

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
