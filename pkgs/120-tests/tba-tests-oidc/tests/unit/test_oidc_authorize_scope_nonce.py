import json
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from http import HTTPStatus as status
from sqlalchemy import select

from tba_auth.crypto import hash_pw
from tba_auth.tables import (
    AuthCode,
    AuthSession,
    Client,
    ClientRegistration,
    Consent,
    Tenant,
    User,
)
from tba_auth.oidc_discovery import ISSUER
from tba_auth.oidc_id_token import verify_id_token
from tba_auth.standards.http.cookies import parse_session_cookie_value


def _active_consent(tenant_id, user_id, client_id, scope="openid profile email"):
    return Consent(
        tenant_id=tenant_id,
        user_id=user_id,
        client_id=client_id,
        scope=scope,
        state="active",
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
async def test_authorize_requires_openid_scope(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T", email="t@example.com", slug="t")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="alice",
        email="alice@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    await async_client.post(
        "/login", json={"identifier": "alice", "password": "password"}
    )

    params = {
        "response_type": "code",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "profile",
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert resp.json()["detail"]["error"] == "invalid_scope"


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_persists_nonce(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T2", email="t2@example.com", slug="t2")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="bob",
        email="bob@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    await async_client.post(
        "/login", json={"identifier": "bob", "password": "password"}
    )

    params = {
        "response_type": "code",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "openid",
        "nonce": "n-0S6_WzA2Mj",
        "login_hint": "bob",
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    query = parse_qs(urlparse(resp.headers["location"]).query)
    code = uuid.UUID(query["code"][0])
    auth_code = await db_session.get(AuthCode, code)
    assert auth_code is not None
    assert auth_code.nonce == "n-0S6_WzA2Mj"
    assert auth_code.scope == "openid"


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_prompt_login_requires_reauth(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T3", email="t3@example.com", slug="t3")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="carol",
        email="carol@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    await async_client.post(
        "/login", json={"identifier": "carol", "password": "password"}
    )

    params = {
        "response_type": "code",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "openid",
        "prompt": "login",
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code in {
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_401_UNAUTHORIZED,
    }
    detail = resp.json().get("detail")
    if isinstance(detail, dict):
        assert detail.get("error") == "login_required"
    else:
        assert "login" in str(detail).lower()


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_login_hint_mismatch_requires_reauth(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T5", email="t5@example.com", slug="t5")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="erin",
        email="erin@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    await async_client.post(
        "/login", json={"identifier": "erin", "password": "password"}
    )

    params = {
        "response_type": "code",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "openid",
        "login_hint": "not_erin",
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code in {
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_401_UNAUTHORIZED,
    }
    detail = resp.json().get("detail")
    if isinstance(detail, dict):
        assert detail.get("error") == "login_required"
    else:
        assert "login" in str(detail).lower()


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_claims_in_id_token(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T6", email="t6@example.com", slug="t6")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="frank",
        email="frank@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    await async_client.post(
        "/login", json={"identifier": "frank", "password": "password"}
    )

    claims_req = json.dumps({"id_token": {"email": {"essential": True}}})
    params = {
        "response_type": "id_token",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "openid email",
        "nonce": "n-1",
        "claims": claims_req,
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    frag = urlparse(resp.headers["location"]).fragment
    qs = parse_qs(frag)
    token = qs["id_token"][0]
    claims = await verify_id_token(token, issuer=ISSUER, audience=str(client_id))
    assert claims["email"] == "frank@example.com"


@pytest.mark.usefixtures("temp_key_file")
@pytest.mark.unit
@pytest.mark.asyncio
async def test_authorize_max_age_requires_recent_login(async_client, db_session):
    tenant_id = uuid.uuid4()
    tenant = Tenant(id=tenant_id, name="T4", email="t4@example.com", slug="t4")
    client_id = uuid.uuid4()
    client = Client(
        id=client_id,
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("secret"),
        redirect_uris="https://client.example/cb",
    )
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        username="dave",
        email="dave@example.com",
        password_hash=hash_pw("password"),
    )
    db_session.add_all([tenant, client, user])
    await db_session.flush()
    db_session.add(_active_consent(tenant_id, user.id, client_id))
    await db_session.commit()

    resp = await async_client.post(
        "/login", json={"identifier": "dave", "password": "password"}
    )
    sid = resp.cookies.get("sid")
    parsed_cookie = parse_session_cookie_value(sid)
    assert parsed_cookie is not None
    session = await db_session.get(AuthSession, parsed_cookie.session_id)
    assert session is not None
    session.auth_time = datetime.now(timezone.utc) - timedelta(seconds=31)
    await db_session.commit()

    params = {
        "response_type": "code",
        "client_id": str(client_id),
        "redirect_uri": "https://client.example/cb",
        "scope": "openid",
        "max_age": 30,
    }
    resp = await async_client.get("/authorize", params=params, follow_redirects=False)
    assert resp.status_code in {
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_401_UNAUTHORIZED,
    }
    detail = resp.json().get("detail")
    if isinstance(detail, dict):
        assert detail.get("error") == "login_required"
    else:
        assert "login" in str(detail).lower()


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
