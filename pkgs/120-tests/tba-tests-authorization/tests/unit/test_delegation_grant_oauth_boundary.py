from __future__ import annotations

import asyncio
import importlib
from types import SimpleNamespace

from unittest.mock import AsyncMock

import pytest



def test_delegation_grant_oauth_boundary_no_policy_ownership_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    oauth_exchange = importlib.import_module(
        "tba_server_identity.token_exchange_runtime"
    )

    class FakeJwt:
        async def async_decode(
            self, token: str, **kwargs: object
        ) -> dict[str, object]:
            if token == "subject-token":
                return {
                    "sub": "bob",
                    "tid": "60000000-0000-4000-8000-000000000002",
                    "scope": "client.read",
                    "iss": "https://issuer.example",
                    "aud": "https://issuer.example/resource",
                    "typ": "access",
                    "act": {"sub": "alice"},
                    "delegation_grant_id": "dgr:stored",
                    "exp": 2_000_000_000,
                    "iat": 1_900_000_000,
                }
            return {
                "sub": "alice",
                "tid": "60000000-0000-4000-8000-000000000002",
                "iss": "https://issuer.example",
                "aud": "https://issuer.example/resource",
                "typ": "access",
                "exp": 2_000_000_000,
                "iat": 1_900_000_000,
            }

        async def async_sign(self, **kwargs: object) -> str:
            return "issued-token"

    captured: dict[str, object] = {}

    async def capture_token_record(
        token: str, claims: dict[str, object], **kwargs: object
    ) -> None:
        captured["token"] = token
        captured["claims"] = claims

    async def capture_audit_event(**kwargs: object) -> None:
        captured["audit"] = kwargs

    async def authenticate_exchange_client(**kwargs: object):
        return oauth_exchange._AuthenticatedExchangeClient(
            client_id="60000000-0000-4000-8000-000000000001",
            tenant_id="60000000-0000-4000-8000-000000000002",
            allowed_scopes=("client.read",),
            allowed_audiences=("https://issuer.example/resource",),
        )

    monkeypatch.setattr(oauth_exchange, "_jwt_coder", FakeJwt())
    monkeypatch.setattr(
        oauth_exchange,
        "deployment_from_request",
        lambda *args, **kwargs: SimpleNamespace(
            issuer="https://issuer.example",
            protected_resource_identifier="https://issuer.example/resource",
            flag_enabled=lambda flag: flag == "enable_rfc8693",
        ),
    )
    monkeypatch.setattr(
        oauth_exchange,
        "build_protected_resource_verifier_contract",
        lambda deployment: SimpleNamespace(
            verifier_logic_id="resource-verifier:test",
            required_claims=("iss", "sub", "aud", "exp", "iat"),
        ),
    )
    monkeypatch.setattr(
        oauth_exchange, "upsert_token_record_async", capture_token_record
    )
    monkeypatch.setattr(oauth_exchange, "append_audit_event_async", capture_audit_event)
    monkeypatch.setattr(
        oauth_exchange,
        "_authenticate_exchange_client",
        authenticate_exchange_client,
    )
    monkeypatch.setattr(
        oauth_exchange,
        "validate_sender_constraint_async",
        AsyncMock(return_value=SimpleNamespace(
            mechanism="bearer",
            cert_thumbprint=None,
            confirmation_claim=None,
            token_type="Bearer",
        )),
    )

    request = SimpleNamespace(
        body=(
            b"grant_type=urn:ietf:params:oauth:grant-type:token-exchange"
            b"&subject_token=subject-token"
            b"&subject_token_type=urn:ietf:params:oauth:token-type:access_token"
            b"&actor_token=actor-token"
            b"&actor_token_type=urn:ietf:params:oauth:token-type:access_token"
            b"&requested_token_type=access_token"
            b"&delegation_grant_id=dgr:stored"
        ),
        method="POST",
        url="https://issuer.example/token/exchange",
        headers={},
    )

    response = asyncio.run(
        oauth_exchange.token_exchange(request=request, db=object())
    )

    claims = captured["claims"]
    linkage = claims["delegation_token_linkage"]
    assert response["access_token"] == "issued-token"
    assert claims["delegation_grant_id"] == "dgr:stored"
    assert linkage["delegation_grant_id"] == "dgr:stored"
    assert linkage["source_token_hash"] != "subject-token"
    assert linkage["actor_token_hash"] != "actor-token"
    assert "DelegationGrantLifecycleService" not in oauth_exchange.__dict__
