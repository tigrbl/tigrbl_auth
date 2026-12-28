import json
import uuid

import pytest
from http import HTTPStatus as status
from sqlalchemy import select

from tba_auth.crypto import hash_pw
from tba_auth.tables import (
    AuthCode,
    Client,
    ClientRegistration,
    Tenant,
    User,
)


from tba_tests_identity.authorization_consent import (
    _active_consent,
)


_NO_CONSENT = object()


async def _authorization_subject(
    async_client,
    db_session,
    *,
    suffix,
    registered_scope=None,
    consent_scope=_NO_CONSENT,
):
    tenant_id = uuid.uuid4()
    client_id = uuid.uuid4()
    username = f"user-{suffix}"
    tenant = Tenant(
        id=tenant_id,
        name=f"Tenant {suffix}",
        email=f"tenant-{suffix}@example.com",
        slug=f"tenant-{suffix}",
    )
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username=username,
        email=f"{username}@example.com",
        password_hash=hash_pw("password"),
    )
    rows = [tenant, client, user]
    if registered_scope is not None:
        rows.append(
            ClientRegistration(
                tenant_id=tenant_id,
                client_id=client_id,
                registration_metadata={"scope": registered_scope},
            )
        )
    if consent_scope is not _NO_CONSENT:
        rows.append(_active_consent(tenant_id, user.id, client_id, consent_scope))
    db_session.add_all(rows[:3])
    await db_session.flush()
    db_session.add_all(rows[3:])
    await db_session.commit()
    await async_client.post(
        "/login", json={"identifier": username, "password": "password"}
    )
    return client_id


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_requires_active_consent(async_client, db_session):
    client_id = await _authorization_subject(
        async_client, db_session, suffix="no-consent"
    )

    response = await async_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": str(client_id),
            "redirect_uri": "https://client.example/cb",
            "scope": "openid",
        },
        follow_redirects=False,
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    detail = response.json().get("detail", response.json())
    assert detail["error"] == "consent_required"
    codes = (
        await db_session.execute(select(AuthCode).where(AuthCode.client_id == client_id))
    ).scalars().all()
    assert codes == []


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_enforces_client_scope_ceiling(async_client, db_session):
    client_id = await _authorization_subject(
        async_client,
        db_session,
        suffix="client-scope",
        registered_scope="openid",
        consent_scope="openid email",
    )

    response = await async_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": str(client_id),
            "redirect_uri": "https://client.example/cb",
            "scope": "openid email",
        },
        follow_redirects=False,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"]["error"] == "invalid_scope"


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_rejects_scopes_beyond_consent(async_client, db_session):
    client_id = await _authorization_subject(
        async_client,
        db_session,
        suffix="consent-scope",
        registered_scope="openid email",
        consent_scope="openid",
    )

    response = await async_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": str(client_id),
            "redirect_uri": "https://client.example/cb",
            "scope": "openid email",
        },
        follow_redirects=False,
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    detail = response.json().get("detail", response.json())
    assert detail["error"] == "consent_required"


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_rejects_unscoped_id_token_claims(async_client, db_session):
    client_id = await _authorization_subject(
        async_client,
        db_session,
        suffix="claim-scope",
        consent_scope="openid",
    )

    response = await async_client.get(
        "/authorize",
        params={
            "response_type": "id_token",
            "client_id": str(client_id),
            "redirect_uri": "https://client.example/cb",
            "scope": "openid",
            "nonce": "n-claims",
            "claims": json.dumps({"id_token": {"email": {"essential": True}}}),
        },
        follow_redirects=False,
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"]["error"] == "invalid_scope"
