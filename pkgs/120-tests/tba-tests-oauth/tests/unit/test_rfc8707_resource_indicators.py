# noqa: E501
"""Tests for OAuth 2.0 Resource Indicators compliance with RFC 8707.

The full RFC 8707 specification text is stored in the specs directory to ensure the tests
validate the stated requirements.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from pathlib import Path

import pytest
import pytest_asyncio
from http import HTTPStatus as status
from httpx import ASGITransport, AsyncClient

from tba_runtime_identity.settings import settings
from tigrbl import TigrblApp
from tba_app_backend_core.surfaces.auth_flows import router
from tba_runtime_identity_storage.engine import get_db
from tba_provider_identity_jose.jwt_coder import JWTCoder
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher


CLIENT_ID = "00000000-0000-0000-0000-000000000000"


class DummyClient:
    id = CLIENT_ID
    tenant_id = "tenant"
    is_active = True
    client_secret_hash = BcryptSecretHasher(rounds=4).hash_secret("secret").encoded


@pytest.fixture(autouse=True)
def token_issue_stub(monkeypatch):
    issued: dict[str, dict] = {}

    async def _fake_issue_token_pair_records(db, *, sub, tid, client_id, **extra):
        audience = extra.get("audience")
        access = f"access:{len(issued) + 1}"
        refresh = f"refresh:{len(issued) + 1}"
        claims = {"sub": sub, "tid": tid}
        if audience is not None:
            claims["aud"] = audience
        issued[access] = claims
        issued[refresh] = {"sub": sub, "tid": tid, "typ": "refresh"}
        return access, refresh

    async def _fake_decode(self, token, **_kwargs):
        return issued[token]

    async def _read_handler_record(model, db, ident):
        return DummyClient()

    async def _first_handler_record(model, db, filters):
        return None

    monkeypatch.setattr("tba_server_identity.token_runtime.read_handler_record", _read_handler_record)
    monkeypatch.setattr("tba_server_identity.token_runtime.first_handler_record", _first_handler_record)
    monkeypatch.setattr("tba_server_identity.token_runtime.issue_token_pair_records", _fake_issue_token_pair_records)
    monkeypatch.setattr("tba_server_identity.token_runtime._require_tls", lambda request, deployment=None: None)
    monkeypatch.setattr(JWTCoder, "async_decode", _fake_decode)
    yield issued


@pytest_asyncio.fixture()
async def token_client():
    app = TigrblApp()
    app.include_router(router)
    app.router.dependency_overrides[get_db] = lambda: AsyncMock()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.unit
@pytest.mark.asyncio
async def test_token_includes_aud_when_resource_provided(
    monkeypatch, token_client, token_issue_stub
):
    """RFC 8707 §2: resource parameter indicates the target resource."""
    mock_user = SimpleNamespace(id="user", tenant_id="tenant", must_change_password=False)
    monkeypatch.setattr(settings, "rfc8707_enabled", True)
    monkeypatch.setattr(
        "tba_server_identity.token_request.authenticate_password",
        AsyncMock(return_value=mock_user),
    )
    resp = await token_client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": "u",
            "password": "p",
            "client_id": CLIENT_ID,
            "client_secret": "secret",
            "resource": "https://rs.example",
        },
    )
    assert resp.status_code == status.HTTP_200_OK
    payload = token_issue_stub[resp.json()["access_token"]]
    assert payload["aud"] == "https://rs.example"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_invalid_resource_returns_error(monkeypatch, token_client):
    """RFC 8707 §2: invalid resource value results in 'invalid_target'."""
    monkeypatch.setattr(settings, "rfc8707_enabled", True)
    monkeypatch.setattr(
        "tba_server_identity.token_request.authenticate_password",
        AsyncMock(side_effect=AssertionError("password backend should not be reached for invalid resource")),
    )
    resp = await token_client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": "u",
            "password": "p",
            "client_id": CLIENT_ID,
            "client_secret": "secret",
            "resource": "not-a-uri",
        },
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert resp.json()["error"] == "invalid_target"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_multiple_resources_uses_first(
    monkeypatch, token_client, token_issue_stub
):
    """RFC 8707 §2: first valid resource is used as audience."""
    mock_user = SimpleNamespace(id="user", tenant_id="tenant", must_change_password=False)
    monkeypatch.setattr(settings, "rfc8707_enabled", True)
    monkeypatch.setattr(
        "tba_server_identity.token_request.authenticate_password",
        AsyncMock(return_value=mock_user),
    )
    resp = await token_client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": "u",
            "password": "p",
            "client_id": CLIENT_ID,
            "client_secret": "secret",
            "resource": ["https://rs.example", "https://api.example"],
        },
    )
    assert resp.status_code == status.HTTP_200_OK
    payload = token_issue_stub[resp.json()["access_token"]]
    assert payload["aud"] == "https://rs.example"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_multiple_resources_with_invalid_returns_error(monkeypatch, token_client):
    """RFC 8707 §2: any invalid resource causes 'invalid_target'."""
    monkeypatch.setattr(settings, "rfc8707_enabled", True)
    monkeypatch.setattr(
        "tba_server_identity.token_request.authenticate_password",
        AsyncMock(side_effect=AssertionError("password backend should not be reached for invalid resource")),
    )
    resp = await token_client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": "u",
            "password": "p",
            "client_id": CLIENT_ID,
            "client_secret": "secret",
            "resource": ["https://rs.example", "not-a-uri"],
        },
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert resp.json()["error"] == "invalid_target"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_feature_flag_disables_resource(
    monkeypatch, token_client, token_issue_stub
):
    """When disabled, resource parameter is ignored."""
    mock_user = SimpleNamespace(id="user", tenant_id="tenant", must_change_password=False)
    monkeypatch.setattr(settings, "rfc8707_enabled", False)
    monkeypatch.setattr(
        "tba_server_identity.token_request.authenticate_password",
        AsyncMock(return_value=mock_user),
    )
    resp = await token_client.post(
        "/token",
        data={
            "grant_type": "password",
            "username": "u",
            "password": "p",
            "client_id": CLIENT_ID,
            "client_secret": "secret",
            "resource": "https://rs.example",
        },
    )
    assert resp.status_code == status.HTTP_200_OK
    payload = token_issue_stub[resp.json()["access_token"]]
    assert "aud" not in payload


# RFC 8707 reference text
RFC8707_SPEC = (Path(__file__).resolve().parents[1] / "specs" / "rfc8707.txt").read_text(encoding="utf-8")
