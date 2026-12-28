from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.crypto import hash_pw
from tba_auth.tables import Client, LogoutState, PushedAuthorizationRequest
from tba_auth.tables import RevokedToken, Tenant, TokenRecord, User

from tba_tests_identity.admin_http import _admin_client, _invoke_rpc, replace_record, typed_values


pytestmark = pytest.mark.integration


async def _create_isolated_tenant(db_session: AsyncSession, *, suffix: str) -> Tenant:
    tenant = Tenant(
        slug=f"tenant-{suffix}",
        name=f"Tenant {suffix}",
        email=f"tenant-{suffix}@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()
    await db_session.refresh(tenant)
    return tenant


async def _create_isolated_user(db_session: AsyncSession, *, tenant_id, suffix: str) -> User:
    user = User(
        tenant_id=tenant_id,
        username=f"user-{suffix}",
        email=f"user-{suffix}@example.com",
        password_hash=hash_pw("TestPassword123!"),
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _create_isolated_client(db_session: AsyncSession, *, tenant_id, suffix: str) -> Client:
    client = Client(
        tenant_id=tenant_id,
        id=uuid4(),
        client_secret_hash=BcryptSecretHasher().hash_secret("client-secret-12345").encoded,
        redirect_uris=f"https://client-{suffix}.example.test/callback",
    )
    client.grant_types = "authorization_code refresh_token"
    client.response_types = "code"
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)
    return client


@pytest.mark.asyncio
async def test_logoutstate_replace_updates_existing_record(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        record = LogoutState(
            status="pending",
            initiated_by="session-end",
            reason="initial",
            frontchannel_required=False,
            backchannel_required=True,
            logout_metadata={"phase": "before"},
        )
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)

        payload = await replace_record(client, db_session, record,
            f"/logoutstate/{record.id}",
            headers={"X-API-Key": "test-admin-key"},
            json={
                "status": "completed",
                "initiated_by": "operator",
                "reason": "verified",
                "frontchannel_required": True,
                "backchannel_required": False,
                "logout_metadata": {"phase": "after"},
            },
        )

        assert payload["id"] == str(record.id)
        assert payload["status"] == "completed"
        assert payload["initiated_by"] == "operator"
        assert payload["logout_metadata"] == {"phase": "after"}


@pytest.mark.asyncio
async def test_pushedauthorizationrequest_replace_updates_existing_record(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    client_row = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        record = PushedAuthorizationRequest(
            request_uri=f"urn:ietf:params:oauth:request_uri:{uuid4()}",
            client_id=client_row.id,
            tenant_id=tenant.id,
            params={"scope": "openid", "prompt": "login"},
            expires_in=90,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=90),
        )
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)

        replacement = {
            "request_uri": f"urn:ietf:params:oauth:request_uri:{uuid4()}",
            "client_id": str(client_row.id),
            "tenant_id": str(tenant.id),
            "params": {"scope": "openid profile", "prompt": "consent"},
            "expires_in": 120,
            "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat(),
        }
        payload = await replace_record(client, db_session, record,
            f"/pushedauthorizationrequest/{record.id}",
            headers={"X-API-Key": "test-admin-key"},
            json=replacement,
        )

        assert payload["id"] == str(record.id)
        assert payload["request_uri"] == replacement["request_uri"]
        assert payload["params"] == replacement["params"]
        assert payload["expires_in"] == 120


@pytest.mark.asyncio
async def test_revokedtoken_replace_updates_existing_record(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    client_row = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        record = RevokedToken(
            token_hash=f"token-hash-{suffix}",
            token_type_hint="access_token",
            subject=f"subject-{suffix}",
            tenant_id=tenant.id,
            client_id=client_row.id,
            revoked_reason="initial",
        )
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)

        payload = await replace_record(client, db_session, record,
            f"/revokedtoken/{record.id}",
            headers={"X-API-Key": "test-admin-key"},
            json={
                "token_hash": f"token-hash-{suffix}-updated",
                "token_type_hint": "refresh_token",
                "subject": f"subject-{suffix}-updated",
                "tenant_id": str(tenant.id),
                "client_id": str(client_row.id),
                "revoked_reason": "rotated",
            },
        )

        assert payload["id"] == str(record.id)
        assert payload["token_hash"] == f"token-hash-{suffix}-updated"
        assert payload["revoked_reason"] == "rotated"


@pytest.mark.asyncio
async def test_tenant_replace_updates_existing_record(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        tenant = await _create_isolated_tenant(db_session, suffix=suffix)

        payload = await replace_record(client, db_session, tenant,
            f"/tenant/{tenant.id}",
            headers={"X-API-Key": "test-admin-key"},
            json={
                "slug": f"tenant-{suffix}-updated",
                "name": f"Tenant {suffix} Updated",
                "email": f"tenant-{suffix}-updated@example.com",
            },
        )

        assert payload["id"] == str(tenant.id)
        assert payload["slug"] == f"tenant-{suffix}-updated"
        assert payload["name"] == f"Tenant {suffix} Updated"
        assert payload["email"] == f"tenant-{suffix}-updated@example.com"


@pytest.mark.asyncio
async def test_tokenrecord_replace_updates_existing_record(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    client_row = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        record = TokenRecord(
            token_hash=f"access-token-{suffix}",
            token_kind="access",
            token_type_hint="Bearer",
            subject=f"user-{suffix}",
            tenant_id=tenant.id,
            client_id=client_row.id,
            scope="openid",
            issuer="https://issuer.example.test",
            claims={"sub": f"user-{suffix}"},
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)

        payload = await replace_record(client, db_session, record,
            f"/tokenrecord/{record.id}",
            headers={"X-API-Key": "test-admin-key"},
            json={
                "token_hash": f"access-token-{suffix}-updated",
                "token_kind": "refresh",
                "token_type_hint": "refresh_token",
                "active": False,
                "subject": f"user-{suffix}-updated",
                "tenant_id": str(tenant.id),
                "client_id": str(client_row.id),
                "scope": "openid profile",
                "issuer": "https://issuer.example.test/updated",
                "claims": {"sub": f"user-{suffix}-updated"},
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat(),
                "revoked_reason": "superseded",
            },
        )

        assert payload["id"] == str(record.id)
        assert payload["token_hash"] == f"access-token-{suffix}-updated"
        assert payload["token_kind"] == "refresh"
        assert payload["active"] is False
        assert payload["revoked_reason"] == "superseded"


@pytest.mark.asyncio
async def test_client_clear_rejects_unsupported_filters_and_delete_is_scoped(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    client_row = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=suffix)
    sibling = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=uuid4().hex[:8])

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        payload = await _invoke_rpc(
            client,
            {"Authorization": "Bearer test-admin-key"},
            "Client.clear",
            {"filters": {"id": str(client_row.id)}},
        )

        # Client has no filterable columns. An unsupported filter must
        # never become a clear-all. Delete just the intended row by ID.
        assert payload["error"]["code"] == -32602
        assert await db_session.scalar(select(Client).where(Client.id == client_row.id)) is client_row
        deleted = await _invoke_rpc(client, {"X-API-Key": "test-admin-key"},
                                    "Client.delete", {"id": str(client_row.id)})
        assert "result" in deleted, deleted

        remaining = await db_session.scalar(select(Client).where(Client.id == client_row.id))
        assert remaining is None
        assert await db_session.scalar(select(Client).where(Client.id == sibling.id)) is sibling


@pytest.mark.asyncio
async def test_tenant_clear_returns_jsonrpc_result_and_deletes_matching_rows(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        payload = await _invoke_rpc(
            client,
            {"Authorization": "Bearer test-admin-key"},
            "Tenant.clear",
            {"filters": {"email": tenant.email}},
        )

        assert "error" not in payload, payload
        assert payload["jsonrpc"] == "2.0"
        assert payload["result"]["deleted"] == 1
        assert await db_session.scalar(select(Tenant).where(Tenant.id == tenant.id)) is None


@pytest.mark.asyncio
async def test_user_clear_is_unregistered_and_preserves_matching_rows(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    user = await _create_isolated_user(db_session, tenant_id=tenant.id, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        payload = await _invoke_rpc(
            client,
            {"Authorization": "Bearer test-admin-key"},
            "User.clear",
            {
                "username": user.username,
                "email": user.email,
                "tenant_id": str(tenant.id),
            },
        )

        assert payload["error"]["code"] == -32601, payload
        remaining = await db_session.scalar(select(User).where(User.id == user.id))
        assert remaining is user


@pytest.mark.asyncio
async def test_pushedauthorizationrequest_create_is_internal_only(
    tmp_path,
    db_session: AsyncSession,
    test_db_engine,
) -> None:
    suffix = uuid4().hex[:8]
    tenant = await _create_isolated_tenant(db_session, suffix=suffix)
    client_row = await _create_isolated_client(db_session, tenant_id=tenant.id, suffix=suffix)

    async with _admin_client(tmp_path, db_session, test_db_engine) as (client, _deployment):
        request_uri = f"urn:ietf:params:oauth:request_uri:{uuid4()}"
        values = {
                "request_uri": request_uri,
                "client_id": str(client_row.id),
                "tenant_id": str(tenant.id),
                "params": {"scope": "openid profile", "prompt": "consent"},
                "expires_in": 180,
                "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=180)).isoformat(),
            }
        payload = await _invoke_rpc(client, {"Authorization": "Bearer test-admin-key"},
                                    "PushedAuthorizationRequest.create", values)
        assert payload["jsonrpc"] == "2.0"
        assert payload["error"]["code"] == -32601
        await PushedAuthorizationRequest.handlers.create.core({
            "db": db_session, "payload": typed_values(PushedAuthorizationRequest, values),
        })
        await db_session.flush()
        created = await db_session.scalar(select(PushedAuthorizationRequest).where(
            PushedAuthorizationRequest.request_uri == request_uri))
        assert created.request_uri == request_uri
        assert created.client_id == client_row.id
        assert created.tenant_id == tenant.id
