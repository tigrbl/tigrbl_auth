"""Integration coverage for the default auth HTTP surface."""

from __future__ import annotations

from http import HTTPStatus as status
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.crypto import hash_pw
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_auth.tables import Client, ClientRegistration
from tba_auth.services.token_service import JWTCoder


from tba_tests_identity.auth_flows import (
    _create_tenant,
    _create_user,
)


async def _register_client(async_client: AsyncClient, tenant_slug: str) -> dict[str, object]:
    response = await async_client.post(
        "/register",
        json={
            "tenant_slug": tenant_slug,
            "redirect_uris": ["https://client.example/callback"],
            "client_name": "Example Client",
            "scope": "openid profile email",
        },
    )
    assert response.status_code == status.HTTP_200_OK
    return response.json()


@pytest.mark.integration
class TestRegistrationFlow:
    async def test_register_client_success(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "register")
        await _create_user(
            db_session,
            tenant,
            username="registration-admin",
            email="registration-admin@example.com",
            is_admin=True,
        )
        login = await async_client.post(
            "/login",
            json={
                "identifier": "registration-admin",
                "password": "TestPassword123!",
            },
        )
        assert login.status_code == status.HTTP_200_OK

        response_data = await _register_client(async_client, tenant.slug)

        assert response_data["redirect_uris"] == ["https://client.example/callback"]
        assert response_data["grant_types"] == ["authorization_code"]
        assert response_data["response_types"] == ["code"]
        assert response_data["token_endpoint_auth_method"] == "client_secret_basic"
        assert response_data["registration_access_token"]
        assert response_data["registration_client_uri"].endswith(
            f"/register/{response_data['client_id']}"
        )
        client_uuid = UUID(str(response_data["client_id"]))

        client = await db_session.scalar(
            select(Client).where(Client.id == client_uuid)
        )
        registration = await db_session.scalar(
            select(ClientRegistration).where(
                ClientRegistration.client_id == client_uuid
            )
        )
        assert client is not None
        assert registration is not None

    async def test_register_client_rejects_cross_tenant_slug(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "register-boundary")
        await _create_user(
            db_session,
            tenant,
            username="boundary-admin",
            email="boundary-admin@example.com",
            is_admin=True,
        )
        login = await async_client.post(
            "/login",
            json={
                "identifier": "boundary-admin",
                "password": "TestPassword123!",
            },
        )
        assert login.status_code == status.HTTP_200_OK

        response = await async_client.post(
            "/register",
            json={"tenant_slug": "missing-tenant", "redirect_uris": ["https://client.example/callback"]},
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["detail"] == (
            "tenant_slug does not match authenticated administrator tenant"
        )

    async def test_register_client_requires_https_redirects(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "register-https")
        await _create_user(
            db_session,
            tenant,
            username="https-registration-admin",
            email="https-registration-admin@example.com",
            is_admin=True,
        )
        login = await async_client.post(
            "/login",
            json={
                "identifier": "https-registration-admin",
                "password": "TestPassword123!",
            },
        )
        assert login.status_code == status.HTTP_200_OK

        response = await async_client.post(
            "/register",
            json={"tenant_slug": tenant.slug, "redirect_uris": ["http://client.example/callback"]},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == "redirect_uris must use https"

    async def test_legacy_register_path_is_removed(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "register-legacy")

        response = await async_client.post(
            "/client/register",
            json={"tenant_slug": tenant.slug, "redirect_uris": ["https://client.example/callback"]},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.integration
class TestLoginFlow:
    async def test_login_with_username_password(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "login-user")
        user = await _create_user(
            db_session,
            tenant,
            username="testuser",
            email="testuser@example.com",
        )

        response = await async_client.post(
            "/login",
            json={"identifier": "testuser", "password": "TestPassword123!"},
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["token_type"] == "bearer"
        assert data["session_id"]
        assert async_client.cookies.get("sid") is not None

        payload = await (await JWTCoder.async_default(revocation_checker=is_revoked_async)).async_decode(data["access_token"])
        assert payload["sub"] == str(user.id)
        assert payload["tid"] == str(tenant.id)

    async def test_login_with_email_password(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "login-email")
        await _create_user(
            db_session,
            tenant,
            username="emailuser",
            email="emailuser@example.com",
        )

        response = await async_client.post(
            "/login",
            json={"identifier": "emailuser@example.com", "password": "TestPassword123!"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["token_type"] == "bearer"

    async def test_login_rejects_invalid_credentials(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "login-invalid")
        await _create_user(
            db_session,
            tenant,
            username="invaliduser",
            email="invaliduser@example.com",
        )

        response = await async_client.post(
            "/login",
            json={"identifier": "invaliduser", "password": "WrongPassword!"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == "invalid credentials"

    async def test_login_rejects_inactive_user(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "login-inactive")
        await _create_user(
            db_session,
            tenant,
            username="inactiveuser",
            email="inactiveuser@example.com",
            is_active=False,
        )

        response = await async_client.post(
            "/login",
            json={"identifier": "inactiveuser", "password": "TestPassword123!"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == "invalid credentials"


@pytest.mark.integration
class TestLogoutEndpoint:
    async def test_logout_post_clears_session_cookie(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "logout-post")
        await _create_user(
            db_session,
            tenant,
            username="logoutuser",
            email="logoutuser@example.com",
        )

        login_response = await async_client.post(
            "/login",
            json={"identifier": "logoutuser", "password": "TestPassword123!"},
        )
        assert login_response.status_code == status.HTTP_200_OK
        assert async_client.cookies.get("sid") is not None

        logout_response = await async_client.post("/logout")

        assert logout_response.status_code == status.HTTP_200_OK
        assert logout_response.json()["status"] == "logged_out"
        assert async_client.cookies.get("sid") is None


@pytest.mark.integration
async def test_authentication_helpers() -> None:
    from tba_auth.crypto import verify_pw

    password = "TestPassword123!"
    hashed = hash_pw(password)

    assert verify_pw(password, hashed) is True
    assert verify_pw("wrong", hashed) is False
