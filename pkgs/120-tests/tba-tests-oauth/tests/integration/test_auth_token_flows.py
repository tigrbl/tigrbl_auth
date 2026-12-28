"""Integration coverage for the default auth HTTP surface."""

from __future__ import annotations

from http import HTTPStatus as status

import pytest
from httpx import AsyncClient, BasicAuth
from sqlalchemy.ext.asyncio import AsyncSession

from tba_runtime_identity.settings import settings
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_auth.services.persistence import get_token_record_async
from tba_auth.services.token_service import JWTCoder, issue_persisted_token_pair


from tba_tests_identity.auth_flows import (
    _create_tenant,
    _create_user,
    _create_confidential_client,
)


@pytest.mark.integration
class TestTokenEndpoint:
    async def test_password_grant_with_client_basic_auth(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "token-password")
        await _create_user(
            db_session,
            tenant,
            username="grantuser",
            email="grantuser@example.com",
        )
        client = await _create_confidential_client(
            db_session,
            tenant,
            secret="password-secret",
        )

        response = await async_client.post(
            "/token",
            data={
                "grant_type": "password",
                "username": "grantuser",
                "password": "TestPassword123!",
            },
            auth=BasicAuth(str(client.id), "password-secret"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["token_type"] == "bearer"

    async def test_refresh_with_valid_token(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "token-refresh")
        user = await _create_user(
            db_session,
            tenant,
            username="refreshuser",
            email="refreshuser@example.com",
        )
        client = await _create_confidential_client(
            db_session,
            tenant,
            secret="refresh-secret",
        )

        jwt_coder = await JWTCoder.async_default(revocation_checker=is_revoked_async)
        access_token, refresh_token = await issue_persisted_token_pair(
            jwt=jwt_coder,
            issuer=settings.issuer,
            audience=settings.protected_resource_identifier,
            sub=str(user.id),
            tid=str(tenant.id),
            client_id=str(client.id),
        )

        response = await async_client.post(
            "/token",
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            auth=BasicAuth(str(client.id), "refresh-secret"),
        )

        assert response.status_code == status.HTTP_200_OK, response.text
        data = response.json()
        assert data["token_type"] == "bearer"
        assert data["access_token"] != access_token
        assert data["refresh_token"] != refresh_token

        used_record = await get_token_record_async(refresh_token)
        successor_record = await get_token_record_async(data["refresh_token"])
        assert used_record is not None
        assert successor_record is not None
        assert used_record.used_at is not None
        assert used_record.refresh_successor_hash == successor_record.token_hash
        assert successor_record.refresh_parent_hash == used_record.token_hash
        assert successor_record.refresh_family_id == used_record.refresh_family_id

    async def test_refresh_with_invalid_token(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "token-invalid")
        client = await _create_confidential_client(
            db_session,
            tenant,
            secret="invalid-secret",
        )

        response = await async_client.post(
            "/token",
            data={"grant_type": "refresh_token", "refresh_token": "invalid.token.here"},
            auth=BasicAuth(str(client.id), "invalid-secret"),
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["error"] == "invalid_grant"

    async def test_refresh_reuse_revokes_the_entire_family(
        self, async_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        tenant = await _create_tenant(db_session, "token-reuse")
        user = await _create_user(
            db_session,
            tenant,
            username="familyuser",
            email="familyuser@example.com",
        )
        client = await _create_confidential_client(
            db_session,
            tenant,
            secret="family-secret",
        )

        jwt_coder = await JWTCoder.async_default(revocation_checker=is_revoked_async)
        _, refresh_token = await issue_persisted_token_pair(
            jwt=jwt_coder,
            issuer=settings.issuer,
            audience=settings.protected_resource_identifier,
            sub=str(user.id),
            tid=str(tenant.id),
            client_id=str(client.id),
        )

        request = {"grant_type": "refresh_token", "refresh_token": refresh_token}
        first = await async_client.post(
            "/token",
            data=request,
            auth=BasicAuth(str(client.id), "family-secret"),
        )
        assert first.status_code == status.HTTP_200_OK

        replay = await async_client.post(
            "/token",
            data=request,
            auth=BasicAuth(str(client.id), "family-secret"),
        )
        assert replay.status_code == status.HTTP_400_BAD_REQUEST
        assert replay.json()["error"] == "invalid_grant"

        child_refresh = first.json()["refresh_token"]
        reused_record = await get_token_record_async(refresh_token)
        child_record = await get_token_record_async(child_refresh)
        assert reused_record is not None and reused_record.reuse_detected_at is not None
        assert child_record is not None and child_record.revoked_reason == "refresh_token_reuse_detected"


@pytest.mark.integration
class TestIntrospectionEndpoint:
    async def test_introspect_valid_access_token(
        self, async_client: AsyncClient, db_session: AsyncSession, enable_rfc7662
    ) -> None:
        tenant = await _create_tenant(db_session, "introspect-valid")
        user = await _create_user(
            db_session,
            tenant,
            username="introspectuser",
            email="introspectuser@example.com",
        )
        client = await _create_confidential_client(db_session, tenant)

        access_token, _ = await issue_persisted_token_pair(
            jwt=await JWTCoder.async_default(revocation_checker=is_revoked_async),
            sub=str(user.id),
            tid=str(tenant.id),
            client_id=str(client.id),
        )

        response = await async_client.post(
            "/introspect",
            data={"token": access_token},
            auth=BasicAuth(str(client.id), "client-secret"),
        )

        assert response.status_code == status.HTTP_200_OK
        payload = response.json()
        assert payload["active"] is True
        assert payload["sub"] == str(user.id)
        assert payload["tid"] == str(tenant.id)

    async def test_introspect_invalid_token(
        self, async_client: AsyncClient, db_session: AsyncSession, enable_rfc7662
    ) -> None:
        tenant = await _create_tenant(db_session, "introspect-invalid")
        client = await _create_confidential_client(db_session, tenant, secret="invalid-token-secret")
        response = await async_client.post(
            "/introspect",
            data={"token": "invalid-token"},
            auth=BasicAuth(str(client.id), "invalid-token-secret"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"active": False}
