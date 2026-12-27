from __future__ import annotations

from http import HTTPStatus as status
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.crypto import hash_pw
from tba_auth.tables import AuthSession, Client, Consent, Tenant, User


@pytest.mark.integration
async def test_login_commits_browser_session_for_authorize(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    tenant = Tenant(
        slug=f"login-authorize-{uuid4().hex[:8]}",
        name="Login Authorize Tenant",
        email="login-authorize@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()

    user = User(
        tenant_id=tenant.id,
        username="authorize-user",
        email="authorize-user@example.com",
        password_hash=hash_pw("TestPassword123!"),
        is_active=True,
    )
    db_session.add(user)

    client = Client(
        tenant_id=tenant.id,
        id=uuid4(),
        client_secret_hash=hash_pw("authorize-secret"),
        redirect_uris="https://client.example/callback",
    )
    db_session.add(client)
    await db_session.flush()
    consent = Consent(
        tenant_id=tenant.id,
        user_id=user.id,
        client_id=client.id,
        scope="openid profile email",
        state="active",
    )
    db_session.add(consent)
    await db_session.commit()

    login = await async_client.post(
        "/login",
        json={"identifier": user.email, "password": "TestPassword123!"},
    )
    assert login.status_code == status.OK, login.text
    session_id = UUID(str(login.json()["session_id"]))
    assert async_client.cookies.get("sid") is not None

    session_row = await db_session.scalar(
        select(AuthSession).where(AuthSession.id == session_id)
    )
    assert session_row is not None
    assert session_row.user_id == user.id

    authorize = await async_client.get(
        "/authorize",
        params={
            "client_id": str(client.id),
            "redirect_uri": "https://client.example/callback",
            "response_type": "code",
            "scope": "openid profile email",
            "state": "login-session-state",
            "code_challenge": "a" * 43,
            "code_challenge_method": "S256",
            "nonce": "login-session-nonce",
        },
    )
    assert authorize.status_code in {
        status.FOUND,
        status.SEE_OTHER,
        status.TEMPORARY_REDIRECT,
    }
    location = authorize.headers["location"]
    assert location.startswith("https://client.example/callback?")
    assert "code=" in location
    assert "state=login-session-state" in location


@pytest.mark.integration
async def test_required_password_change_blocks_authorization_until_replaced(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    tenant = Tenant(
        slug=f"required-change-{uuid4().hex[:8]}",
        name="Required Change Tenant",
        email="required-change@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()

    user = User(
        tenant_id=tenant.id,
        username="bootstrap-user",
        email="bootstrap-user@example.com",
        password_hash=hash_pw("TemporaryPassword123!"),
        is_active=True,
        must_change_password=True,
    )
    db_session.add(user)
    client = Client(
        tenant_id=tenant.id,
        id=uuid4(),
        client_secret_hash=hash_pw("required-change-secret"),
        redirect_uris="https://client.example/callback",
    )
    db_session.add(client)
    await db_session.flush()
    consent = Consent(
        tenant_id=tenant.id,
        user_id=user.id,
        client_id=client.id,
        scope="openid profile email",
        state="active",
    )
    db_session.add(consent)
    await db_session.commit()

    login = await async_client.post(
        "/login",
        json={
            "identifier": user.email,
            "password": "TemporaryPassword123!",
        },
    )
    assert login.status_code == status.PRECONDITION_REQUIRED
    assert login.json()["error"] == "password_change_required"
    assert "access_token" not in login.json()
    assert async_client.cookies.get("sid") is None
    assert await db_session.scalar(
        select(AuthSession).where(AuthSession.user_id == user.id)
    ) is None

    params = {
        "client_id": str(client.id),
        "redirect_uri": "https://client.example/callback",
        "response_type": "code",
        "scope": "openid profile email",
        "state": "required-change-state",
        "code_challenge": "a" * 43,
        "code_challenge_method": "S256",
    }
    blocked = await async_client.get("/authorize", params=params)
    assert blocked.status_code == status.UNAUTHORIZED
    assert blocked.json()["detail"]["error"] == "login_required", blocked.text

    unchanged = await async_client.post(
        "/login/password-change",
        json={
            "identifier": user.email,
            "current_password": "TemporaryPassword123!",
            "new_password": "TemporaryPassword123!",
        },
    )
    assert unchanged.status_code == status.BAD_REQUEST

    changed = await async_client.post(
        "/login/password-change",
        json={
            "identifier": user.email,
            "current_password": "TemporaryPassword123!",
            "new_password": "PermanentPassword456!",
        },
    )
    assert changed.status_code == status.OK
    assert changed.json()["password_changed"] is True

    old_login = await async_client.post(
        "/login",
        json={
            "identifier": user.email,
            "password": "TemporaryPassword123!",
        },
    )
    assert old_login.status_code == status.BAD_REQUEST

    new_login = await async_client.post(
        "/login",
        json={
            "identifier": user.email,
            "password": "PermanentPassword456!",
        },
    )
    assert new_login.status_code == status.OK, new_login.text

    authorized = await async_client.get("/authorize", params=params)
    assert authorized.status_code in {
        status.FOUND,
        status.SEE_OTHER,
        status.TEMPORARY_REDIRECT,
    }
