"""Integration test for token exchange flow on the canon tba_auth app."""

import time
from uuid import uuid4

import pytest
from httpx import AsyncClient

from tba_auth import encode_jwt, decode_jwt
from tba_auth.crypto import hash_pw
from tba_auth.tables import Client, Tenant
from tba_auth.rfc.rfc8693 import TOKEN_EXCHANGE_GRANT_TYPE, TokenType
import tba_server_identity.token_exchange_runtime as token_exchange_runtime
from tba_runtime_identity.settings import settings


@pytest.mark.integration
@pytest.mark.asyncio
async def test_token_exchange_flow(
    async_client: AsyncClient,
    db_session,
    enable_rfc8693,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Server should issue a new access token with requested scope."""
    target = settings.protected_resource_identifier
    tenant = Tenant(id=uuid4(), slug="exchange", name="Exchange", email="exchange@example.test")
    client = Client(
        id=uuid4(), tenant_id=tenant.id, client_secret_hash=hash_pw("exchange-secret"),
        redirect_uris="https://client.example/callback", grant_types=TOKEN_EXCHANGE_GRANT_TYPE,
    )
    db_session.add_all([tenant, client])
    await db_session.commit()

    async def _authenticate(**kwargs):
        return token_exchange_runtime._AuthenticatedExchangeClient(
            client_id=str(client.id),
            tenant_id=str(tenant.id),
            allowed_scopes=("read", "write"),
            allowed_audiences=(target,),
        )

    monkeypatch.setattr(
        token_exchange_runtime,
        "_authenticate_exchange_client",
        _authenticate,
    )
    subject_token = encode_jwt(
        sub="user123",
        tid=str(tenant.id),
        iss=settings.issuer,
        aud=target,
        typ="access",
        scope="read write",
        exp=int(time.time()) + 3600,
    )
    payload = {
        "grant_type": TOKEN_EXCHANGE_GRANT_TYPE,
        "subject_token": subject_token,
        "subject_token_type": TokenType.ACCESS_TOKEN.value,
        "audience": target,
        "scope": "read",
    }
    response = await async_client.post("/token/exchange", data=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["token_type"].lower() == "bearer"
    claims = decode_jwt(data["access_token"])
    assert claims["sub"] == "user123"
    assert claims["tid"] == str(tenant.id)
    assert claims["scope"] == "read"
