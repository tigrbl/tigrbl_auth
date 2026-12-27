import time
import pytest
from httpx import AsyncClient
from http import HTTPStatus as status
from tba_provider_identity_jose.framework import ExportPolicy, KeyUse, KeyAlg, KeyClass, KeySpec, LocalKeyProvider

from tba_auth import encode_jwt, decode_jwt
from tba_auth.crypto import hash_pw
from tba_auth.tables import Client, Tenant, User
from tba_auth.rfc.rfc9449_dpop import (
    makeProof,
    jwk_from_public_key,
    jwk_thumbprint,
)
from tba_auth.rfc.rfc8693 import TOKEN_EXCHANGE_GRANT_TYPE, TokenType
import tba_server_identity.token_exchange_runtime as token_exchange_runtime
from tba_runtime_identity.settings import settings


@pytest.fixture
def enable_dpop(monkeypatch):
    monkeypatch.setattr(settings, "enable_rfc9449", True)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_worker_enrollment_flow_dpop(
    async_client: AsyncClient,
    db_session,
    enable_dpop,
    enable_rfc8693,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant = Tenant(slug="worker-tenant", name="Worker Tenant", email="wt@example.com")
    db_session.add(tenant)
    await db_session.commit()
    worker = User(
        tenant_id=tenant.id,
        username="worker1",
        email="worker1@example.com",
        password_hash=hash_pw("SecretPwd123!"),
    )
    client = Client(
        tenant_id=tenant.id, client_secret_hash=hash_pw("worker-secret"),
        redirect_uris="https://client.example/callback", grant_types=TOKEN_EXCHANGE_GRANT_TYPE,
    )
    db_session.add_all([worker, client])
    await db_session.commit()

    target = settings.protected_resource_identifier

    async def _authenticate(**kwargs):
        return token_exchange_runtime._AuthenticatedExchangeClient(
            client_id=str(client.id),
            tenant_id=str(tenant.id),
            allowed_scopes=(),
            allowed_audiences=(target,),
        )

    monkeypatch.setattr(
        token_exchange_runtime,
        "_authenticate_exchange_client",
        _authenticate,
    )
    enrollment = encode_jwt(
        sub=str(worker.id),
        tid=str(tenant.id),
        iss=settings.issuer,
        aud=target,
        typ="access",
        exp=int(time.time()) + 3600,
    )

    kp = LocalKeyProvider()
    spec = KeySpec(
        klass=KeyClass.asymmetric,
        alg=KeyAlg.ED25519,
        uses=(KeyUse.SIGN,),
        export_policy=ExportPolicy.SECRET_WHEN_ALLOWED,
    )
    ref = await kp.create_key(spec)
    jwk = jwk_from_public_key(ref.public or b"")
    jkt = jwk_thumbprint(jwk)
    proof = makeProof(ref, "POST", "https://test/token/exchange")

    resp = await async_client.post(
        "/token/exchange",
        data={
            "grant_type": TOKEN_EXCHANGE_GRANT_TYPE,
            "subject_token": enrollment,
            "subject_token_type": TokenType.ACCESS_TOKEN.value,
            "audience": target,
        },
        headers={"DPoP": proof},
    )
    assert resp.status_code == status.HTTP_200_OK, resp.text
    token = resp.json()["access_token"]
    claims = decode_jwt(token)
    assert claims.get("cnf", {}).get("jkt") == jkt

    proof2 = makeProof(ref, "GET", "https://test/userinfo", access_token=token)
    headers = {"Authorization": f"Bearer {token}", "DPoP": proof2}
    ok = await async_client.get("/userinfo", headers=headers)
    assert ok.status_code == status.HTTP_200_OK, ok.text
    assert ok.json()["sub"] == str(worker.id)

    replay = await async_client.get("/userinfo", headers=headers)
    assert replay.status_code == status.HTTP_401_UNAUTHORIZED, replay.text

    fail = await async_client.get(
        "/userinfo", headers={"Authorization": f"Bearer {token}"}
    )
    assert fail.status_code == status.HTTP_401_UNAUTHORIZED
