from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from tba_app_backend_core.surfaces import TABLE_RESOURCES, admin_resource_path_prefixes
from tba_auth.crypto import hash_pw
from tba_auth.services.session_service import observe_token_response
from tba_auth.tables import AuditEvent, Client, Consent, Tenant, User
from tba_runtime_identity_storage.operator_store import OperationContext
from tba_runtime_identity_storage.resource_service import create_resource
from tba_tests_identity.admin_http import _admin_client, _invoke_rpc

pytestmark = pytest.mark.integration


async def _seed_db_records(db_session: AsyncSession) -> dict[str, str]:
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        slug=f"admin-{suffix}",
        name=f"Admin Tenant {suffix}",
        email=f"admin-{suffix}@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()

    user = User(
        tenant_id=tenant.id,
        username=f"admin-user-{suffix}",
        email=f"admin-user-{suffix}@example.com",
        password_hash=hash_pw("TestPassword123!"),
    )
    db_session.add(user)
    await db_session.commit()

    client = Client(
        tenant_id=tenant.id,
        id=uuid4(),
        client_secret_hash=BcryptSecretHasher().hash_secret("client-secret-12345").encoded,
        redirect_uris=f"https://client-{suffix}.example.test/callback",
    )
    client.grant_types = "authorization_code refresh_token"
    client.response_types = "code"
    db_session.add(client)
    await db_session.commit()

    consent = Consent(
        tenant_id=tenant.id,
        user_id=user.id,
        client_id=client.id,
        scope="openid profile",
        claims={"sub": str(user.id)},
        state="active",
        granted_at=datetime.now(timezone.utc),
    )
    db_session.add(consent)

    audit = AuditEvent(
        tenant_id=tenant.id,
        actor_user_id=user.id,
        actor_client_id=client.id,
        event_type="test.audit",
        target_type="client",
        target_id=str(client.id),
        outcome="success",
        details={"source": "integration-test"},
        occurred_at=datetime.now(timezone.utc),
    )
    db_session.add(audit)
    await db_session.commit()

    return {
        "tenant_id": str(tenant.id),
        "user_id": str(user.id),
        "client_id": str(client.id),
    }


def _seed_operator_records(seed_ids: dict[str, str], deployment) -> None:
    repo_root = Path.cwd()
    tenant_id = seed_ids["tenant_id"]
    client_id = seed_ids["client_id"]
    user_id = seed_ids["user_id"]

    create_resource(
        OperationContext(
            repo_root=repo_root,
            command="seed-session",
            resource="session",
            actor="integration-test",
            profile=deployment.profile,
            tenant=tenant_id,
            issuer=deployment.issuer,
        ),
        record_id="session-integration",
        patch={
            "user_id": user_id,
            "tenant_id": tenant_id,
            "username": "integration-user",
            "client_id": client_id,
            "auth_time": datetime.now(timezone.utc).isoformat(),
            "session_state": "active",
            "metadata": {"source": "integration-test"},
        },
        if_exists="update",
    )

    create_resource(
        OperationContext(
            repo_root=repo_root,
            command="seed-key",
            resource="keys",
            actor="integration-test",
            profile=deployment.profile,
            tenant=tenant_id,
            issuer=deployment.issuer,
        ),
        record_id="kid-integration",
        patch={
            "kid": "kid-integration",
            "label": "integration-key",
            "alg": "EdDSA",
            "use": "sig",
            "kty": "OKP",
            "curve": "Ed25519",
        },
        if_exists="update",
    )

    observe_token_response(
        repo_root,
        access_token="rpc-access-token",
        actor="integration-test",
        tenant=tenant_id,
        issuer=deployment.issuer,
        details={
            "client_id": client_id,
            "subject": user_id,
            "scope": "openid profile",
        },
    )


def _admin_rest_operations(openapi: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    prefixes = admin_resource_path_prefixes()
    operations: dict[tuple[str, str], dict[str, Any]] = {}
    for path, path_item in openapi.get("paths", {}).items():
        if not any(path == prefix or path.startswith(f"{prefix}/") for prefix in prefixes):
            continue
        for method, operation in path_item.items():
            if isinstance(operation, dict):
                operations[(method.lower(), path)] = operation
    return operations


def _rpc_table_methods(openrpc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    prefixes = admin_resource_path_prefixes()
    resource_names = {resource.__name__ for resource in TABLE_RESOURCES}
    methods: dict[str, dict[str, Any]] = {}
    for item in openrpc.get("methods", []):
        method_name = str(item["name"])
        if method_name.split(".", 1)[0] not in resource_names:
            continue
        bindings = item.get("x-tigrbl-surface", {}).get("bindings", [])
        has_table_binding = any(
            binding.get("proto") == "http.rest"
            and isinstance(binding.get("path"), str)
            and any(
                binding["path"] == prefix or binding["path"].startswith(f"{prefix}/")
                for prefix in prefixes
            )
            for binding in bindings
        )
        if has_table_binding:
            methods[method_name] = item
    return methods


async def _exercise_rest_operation(
    client: AsyncClient,
    method: str,
    path: str,
    headers: dict[str, str],
    operation: dict[str, Any],
    openapi: dict[str, Any],
) -> None:
    fake_uuid = "00000000-0000-0000-0000-000000000099"
    concrete_path = path.replace("{id}", fake_uuid).replace("{item_id}", fake_uuid)

    external = await client.external.request(method.upper(), concrete_path, headers=headers, json={})
    assert external.status_code == HTTPStatus.NOT_FOUND, (method, path, external.text)

    if "{id}" not in path and "{item_id}" not in path:
        if method == "get":
            response = await client.get(concrete_path, headers=headers)
            assert response.status_code == HTTPStatus.OK, response.text
            if operation["operationId"].endswith(".count"):
                assert type(response.json()["count"]) is int
                assert response.json()["count"] >= 0
            else:
                assert isinstance(response.json(), list)
            return
        if method == "post":
            response = await client.post(concrete_path, headers=headers, json={})
            assert response.status_code in {
                HTTPStatus.OK,
                HTTPStatus.CREATED,
                HTTPStatus.BAD_REQUEST,
                HTTPStatus.UNPROCESSABLE_ENTITY,
            }, response.text
            return
        if method == "delete":
            response = await client.delete(concrete_path, headers=headers)
            assert response.status_code in {
                HTTPStatus.OK,
                HTTPStatus.NO_CONTENT,
                HTTPStatus.BAD_REQUEST,
                HTTPStatus.NOT_FOUND,
                HTTPStatus.UNPROCESSABLE_ENTITY,
                HTTPStatus.NOT_IMPLEMENTED,
            }, response.text
            return
    else:
        if method == "get":
            response = await client.get(concrete_path, headers=headers)
            if operation["operationId"].endswith(".exists"):
                assert response.status_code == HTTPStatus.OK
                assert response.json() == {"exists": False}
            else:
                assert response.status_code in {HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_ENTITY}, response.text
            return
        if method in {"patch", "put", "post"}:
            response = await client.request(
                method.upper(),
                concrete_path,
                headers=headers,
                json=_rest_request_payload(operation, openapi),
            )
            assert response.status_code in {
                HTTPStatus.OK,
                HTTPStatus.BAD_REQUEST,
                HTTPStatus.CONFLICT,
                HTTPStatus.NOT_FOUND,
                HTTPStatus.UNPROCESSABLE_ENTITY,
                HTTPStatus.INTERNAL_SERVER_ERROR,
            }, response.text
            return
        if method == "delete":
            response = await client.delete(concrete_path, headers=headers)
            assert response.status_code in {HTTPStatus.OK, HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_ENTITY}, response.text
            return

    raise AssertionError(f"Unhandled REST admin operation: {method.upper()} {path}")


def _sample_schema_value(schema: dict[str, Any]) -> Any:
    any_of = schema.get("anyOf")
    if isinstance(any_of, list) and any_of:
        preferred = next(
            (candidate for candidate in any_of if candidate.get("type") != "null"),
            any_of[0],
        )
        return _sample_schema_value(preferred)
    one_of = schema.get("oneOf")
    if isinstance(one_of, list) and one_of:
        return _sample_schema_value(one_of[0])
    examples = schema.get("examples")
    if isinstance(examples, list) and examples:
        return examples[0]
    if "default" in schema and schema["default"] is not None:
        return schema["default"]

    schema_type = schema.get("type")
    schema_format = schema.get("format")
    if schema_format == "uuid":
        return "00000000-0000-0000-0000-000000000099"
    if schema_format == "date-time":
        return datetime.now(timezone.utc).isoformat()
    if schema_type == "string":
        return "integration-test"
    if schema_type == "integer":
        return 1
    if schema_type == "number":
        return 1
    if schema_type == "boolean":
        return True
    if schema_type == "array":
        item_schema = schema.get("items", {})
        return [_sample_schema_value(item_schema if isinstance(item_schema, dict) else {})]
    if schema_type == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        payload: dict[str, Any] = {}
        for name in required:
            prop_schema = properties.get(name, {})
            payload[str(name)] = _sample_schema_value(prop_schema if isinstance(prop_schema, dict) else {})
        return payload
    return {}


def _resolve_schema_ref(openapi: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    current = schema
    while isinstance(current, dict) and "$ref" in current:
        ref = str(current["$ref"])
        prefix = "#/components/schemas/"
        if not ref.startswith(prefix):
            break
        name = ref[len(prefix) :]
        current = openapi.get("components", {}).get("schemas", {}).get(name, {})
    return current if isinstance(current, dict) else {}


def _rest_request_payload(operation: dict[str, Any], openapi: dict[str, Any] | None = None) -> dict[str, Any]:
    request_body = operation.get("requestBody", {})
    content = request_body.get("content", {})
    schema = (
        content.get("application/json", {}).get("schema")
        or content.get("application/*+json", {}).get("schema")
        or {}
    )
    if openapi is not None:
        schema = _resolve_schema_ref(openapi, schema if isinstance(schema, dict) else {})
    return _sample_schema_value(schema if isinstance(schema, dict) else {})


def _build_rpc_params(method_schema: dict[str, Any]) -> dict[str, Any]:
    params = method_schema.get("params", [])
    if not params:
        return {}
    schema = params[0].get("schema", {})
    return _sample_schema_value(schema if isinstance(schema, dict) else {})


@pytest.mark.asyncio
async def test_admin_rest_table_endpoints_are_all_exercised(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        openapi = (await client.get("/openapi.json")).json()
        operations = _admin_rest_operations(openapi)
        headers = {"X-API-Key": "test-admin-key"}

        observed: set[tuple[str, str]] = set()
        for method, path in sorted(operations):
            await _exercise_rest_operation(client, method, path, headers, operations[(method, path)], openapi)
            observed.add((method, path))

    assert observed
    assert observed == set(operations)
    assert len({resource.__name__ for resource in TABLE_RESOURCES}) == len(TABLE_RESOURCES)


@pytest.mark.asyncio
async def test_admin_jsonrpc_table_methods_are_all_exercised(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, deployment):
        seed_ids = await _seed_db_records(db_session)
        await asyncio.to_thread(_seed_operator_records, seed_ids, deployment)
        openrpc = (await client.get("/openrpc.json")).json()
        methods = _rpc_table_methods(openrpc)
        headers = {"Authorization": "Bearer test-admin-key"}

        observed: set[str] = set()
        for method_name in sorted(methods):
            params = {
                "Tenant.clear": {"filters": {"email": "absent@example.test"}},
                "Client.clear": {"filters": {"id": seed_ids["client_id"]}},
            }.get(method_name, {})
            payload = await _invoke_rpc(client, headers, method_name, params)
            if payload.get("error", {}).get("code") == -32603:
                payload = await _invoke_rpc(
                    client,
                    headers,
                    method_name,
                    _build_rpc_params(methods[method_name]),
                )
            observed.add(method_name)
            bindings = methods[method_name]["x-tigrbl-surface"]["bindings"]
            if not any(b["proto"] == "http.jsonrpc" for b in bindings):
                assert payload["error"]["code"] == -32601, payload
            if "error" in payload:
                assert payload["error"]["code"] != -32603, payload
            else:
                assert "result" in payload, payload

    assert observed == set(methods)
    assert observed
