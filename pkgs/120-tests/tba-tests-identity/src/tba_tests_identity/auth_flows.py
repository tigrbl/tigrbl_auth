"""Tenant, user and client fixtures for HTTP authentication flows."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from tba_provider_identity_jose.key_management import hash_pw
from tba_storage_core.tables import Client, Tenant, User


def _unique_tenant(label: str) -> Tenant:
    suffix = uuid4().hex[:8]
    return Tenant(
        slug=f"{label}-{suffix}",
        name=f"{label.title()} Tenant",
        email=f"{label}-{suffix}@example.com",
    )


async def _create_tenant(db_session: AsyncSession, label: str) -> Tenant:
    tenant = _unique_tenant(label)
    db_session.add(tenant)
    await db_session.commit()
    return tenant


async def _create_user(
    db_session: AsyncSession,
    tenant: Tenant,
    *,
    username: str,
    email: str,
    password: str = "TestPassword123!",
    is_active: bool = True,
    is_admin: bool = False,
) -> User:
    user = User(
        tenant_id=tenant.id,
        username=username,
        email=email,
        password_hash=hash_pw(password),
        is_active=is_active,
        is_admin=is_admin,
    )
    db_session.add(user)
    await db_session.commit()
    return user


async def _create_confidential_client(
    db_session: AsyncSession,
    tenant: Tenant,
    *,
    secret: str = "client-secret",
) -> Client:
    client = Client(
        tenant_id=tenant.id,
        id=uuid4(),
        client_secret_hash=hash_pw(secret),
        redirect_uris="https://client.example/callback",
    )
    db_session.add(client)
    await db_session.commit()
    return client
