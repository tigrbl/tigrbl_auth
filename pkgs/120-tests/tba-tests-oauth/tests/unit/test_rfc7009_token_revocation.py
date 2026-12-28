"""Tests for OAuth 2.0 Token Revocation compliance with RFC 7009."""

from http import HTTPStatus as status
from uuid import uuid4

import pytest
from httpx import AsyncClient, BasicAuth
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.runtime_cfg import settings
from tba_auth.tables import Client, Tenant
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_runtime_identity_storage.token_persistence import upsert_token_record_async

# RFC 7009 specification excerpt for reference within tests
RFC7009_SPEC = """
RFC 7009 - OAuth 2.0 Token Revocation

2.2. Revocation Response
   The authorization server responds with HTTP status code 200
   in all cases, even if the token is invalid.
"""


async def _create_client(db_session: AsyncSession, label: str) -> Client:
    suffix = uuid4().hex[:8]
    tenant = Tenant(
        slug=f"revoke-{label}-{suffix}",
        name=f"Revoke {label.title()} {suffix}",
        email=f"revoke-{label}-{suffix}@example.com",
    )
    db_session.add(tenant)
    await db_session.commit()
    client = Client(
        id=uuid4(),
        tenant_id=tenant.id,
        client_secret_hash=BcryptSecretHasher()
        .hash_secret(f"{label}-secret")
        .encoded,
        redirect_uris="https://client.example/callback",
    )
    db_session.add(client)
    await db_session.commit()
    return client


async def _store_client_token(token: str, client: Client) -> None:
    await upsert_token_record_async(
        token,
        {"client_id": str(client.id), "sub": "revocation-subject"},
        token_kind="access",
        token_type_hint="access_token",
    )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_revoke_returns_200_and_marks_token_revoked(
    enable_rfc7009,
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """RFC 7009 §2.2: Revocation returns HTTP 200 and token becomes invalid."""
    client = await _create_client(db_session, "owner")
    await _store_client_token("abc", client)
    resp = await async_client.post(
        "/revoke",
        data={"token": "abc"},
        auth=BasicAuth(str(client.id), "owner-secret"),
    )
    assert resp.status_code == status.HTTP_200_OK
    assert await is_revoked_async("abc")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_revoke_returns_200_for_unknown_token(
    enable_rfc7009,
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """RFC 7009 §2.2: Endpoint must return HTTP 200 even for unknown tokens."""
    client = await _create_client(db_session, "unknown")
    resp = await async_client.post(
        "/revoke",
        data={"token": "nonexistent"},
        auth=BasicAuth(str(client.id), "unknown-secret"),
    )
    assert resp.status_code == status.HTTP_200_OK
    assert not await is_revoked_async("nonexistent")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_revoke_rejects_unauthenticated_caller(
    enable_rfc7009,
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    owner = await _create_client(db_session, "unauthenticated-owner")
    await _store_client_token("unauthenticated-victim", owner)

    resp = await async_client.post(
        "/revoke",
        data={"token": "unauthenticated-victim"},
    )

    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
    assert not await is_revoked_async("unauthenticated-victim")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_revoke_does_not_mutate_foreign_client_token(
    enable_rfc7009,
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    owner = await _create_client(db_session, "victim")
    attacker = await _create_client(db_session, "attacker")
    await _store_client_token("foreign-token", owner)

    resp = await async_client.post(
        "/revoke",
        data={"token": "foreign-token"},
        auth=BasicAuth(str(attacker.id), "attacker-secret"),
    )

    assert resp.status_code == status.HTTP_200_OK
    assert not await is_revoked_async("foreign-token")


@pytest.mark.unit
@pytest.mark.asyncio
async def test_revoke_returns_404_when_disabled(
    monkeypatch,
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    """RFC 7009: Revocation endpoint is unavailable when support is disabled."""
    client = await _create_client(db_session, "disabled")
    await _store_client_token("disabled-token", client)
    monkeypatch.setattr(settings, "enable_rfc7009", False)
    resp = await async_client.post(
        "/revoke",
        data={"token": "disabled-token"},
        auth=BasicAuth(str(client.id), "disabled-secret"),
    )
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert not await is_revoked_async("disabled-token")
