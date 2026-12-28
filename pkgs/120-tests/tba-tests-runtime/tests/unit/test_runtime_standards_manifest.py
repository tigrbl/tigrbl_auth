import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from tba_auth import standard_version, standards_manifest

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[5]
        / "pkgs/090-backend-apps/tba-app-backend-public/src"
    ),
)
from tba_app_backend_public import PUBLIC_BACKEND_APP_CONTRACT  # noqa: E402
from tba_runtime_identity.deployment import resolve_deployment
from tba_app_backend_core import build_app


def test_runtime_manifest_exposes_exact_protocol_owner_versions() -> None:
    manifest = {item["family"]: item for item in standards_manifest()}
    assert manifest["oid4vci"]["version"] == "1.0"
    assert manifest["oid4vp"]["version"] == "1.0"
    assert manifest["haip"]["version"] == "1.0"
    assert manifest["set"]["version"] == "RFC8417"
    assert manifest["eat"]["version"] == "RFC9711"
    assert manifest["sd-jwt-vc"]["status"] == "active-draft"
    assert standard_version("gnap").version == "RFC9635"


def test_public_backend_app_contract_consumes_runtime_protocol_truth() -> None:
    assert "standards-manifest" in PUBLIC_BACKEND_APP_CONTRACT.production_capabilities
    assert "tba-protocol-oid4vci" in PUBLIC_BACKEND_APP_CONTRACT.consumed_packages
    assert "tba-protocol-oid4vp" in PUBLIC_BACKEND_APP_CONTRACT.consumed_packages
    assert "tba-profile-haip" in PUBLIC_BACKEND_APP_CONTRACT.consumed_packages


def test_standards_manifest_is_mounted_from_runtime_capability_truth() -> None:
    deployment = resolve_deployment(product_surface="public-app")
    assert deployment.capability_enabled("standards-manifest")
    app = build_app(deployment=deployment)
    paths = {
        getattr(route, "path", None) or getattr(route, "path_template", None)
        for route in getattr(app, "_routes", ())
    }
    assert "/standards" in paths


@pytest.mark.anyio
async def test_advanced_protocol_routes_are_mounted_and_fail_closed_without_components() -> (
    None
):
    app = build_app(deployment=resolve_deployment(product_surface="public-app"))
    requests = (
        (
            "/credential",
            {"credential_configuration_id": "employee", "format": "dc+sd-jwt"},
        ),
        (
            "/presentation/verify",
            {
                "holder": "holder",
                "vp_token": "token",
                "authorization_request": {
                    "client_id": "verifier",
                    "nonce": "nonce",
                    "accepted_formats": ["dc+sd-jwt"],
                },
            },
        ),
        (
            "/access/v1/evaluation",
            {
                "subject": {"type": "user", "id": "alice"},
                "action": {"type": "action", "id": "read"},
                "resource": {"type": "document", "id": "one"},
            },
        ),
        ("/gnap/tx", {"access_token": {"access": ["read"]}, "client": "key"}),
        ("/security-events/receive", {"set": "encoded"}),
        ("/attestations/appraise", {"profile": "eat", "claims": {}}),
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for path, payload in requests:
            response = await client.post(path, json=payload)
            assert response.status_code == 503, (path, response.text)


@pytest.mark.anyio
async def test_public_routes_dispatch_to_configured_protocol_components():
    app = build_app(deployment=resolve_deployment(product_surface="public-app"))
    issuance = Mock(return_value={"credential": "issued"})
    verify = Mock(return_value={"verified": True})
    evaluate = Mock(return_value={"decision": True})
    negotiate = Mock(return_value={"continue": {"uri": "https://as.example/tx/1"}})
    appraise = AsyncMock(return_value={"result": "accepted"})
    app.state.tba_protocol_components = {
        "oid4vci": SimpleNamespace(credential=issuance),
        "oid4vp": SimpleNamespace(verify=verify),
        "authzen": SimpleNamespace(access_evaluation=evaluate),
        "gnap": negotiate,
        "attestation": SimpleNamespace(appraise=appraise),
    }
    credential = {"credential_configuration_id": "employee", "format": "dc+sd-jwt"}
    authorization = {"client_id": "verifier", "nonce": "nonce"}
    evaluation = {
        "subject": {"type": "user", "id": "alice"},
        "action": {"type": "action", "id": "read"},
        "resource": {"type": "document", "id": "one"},
    }
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/standards")
        assert response.status_code == 200
        assert response.json()["standards"] == list(standards_manifest())
        for path, body, expected in (
            ("/credential", credential, {"credential": "issued"}),
            (
                "/presentation/verify",
                {
                    "holder": "holder",
                    "vp_token": "token",
                    "authorization_request": authorization,
                },
                {"verified": True},
            ),
            ("/access/v1/evaluation", evaluation, {"decision": True}),
            (
                "/gnap/tx",
                {"subject": {"sub_ids": ["email"]}, "client": "key"},
                {"continue": {"uri": "https://as.example/tx/1"}},
            ),
            (
                "/attestations/appraise",
                {"profile": "eat", "claims": {"nonce": "abc"}},
                {"result": "accepted"},
            ),
        ):
            response = await client.post(
                path, json=body, headers={"OAuth-Client-Attestation": "wallet"}
            )
            assert response.status_code == 200, (path, response.text)
            assert response.json() == expected
    issuance.assert_called_once_with(credential, wallet_attestation="wallet")
    verify.assert_called_once_with("holder", "token", authorization)
    evaluate.assert_called_once_with(evaluation)
    negotiate.assert_called_once()
    assert negotiate.call_args.args[0].client == "key"
    assert negotiate.call_args.args[0].subject == {"sub_ids": ["email"]}
    appraise.assert_awaited_once()
    evidence = appraise.await_args.args[0]
    assert evidence.profile == "eat"
    assert evidence.claims == {"nonce": "abc"}
