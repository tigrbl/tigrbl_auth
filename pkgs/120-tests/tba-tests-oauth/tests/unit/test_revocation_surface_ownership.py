from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest

import tba_app_backend_core.surfaces.revocation_surface as revocation_module
from tba_app_backend_core.surfaces.revocation_surface import (
    include_revocation_endpoint,
    router,
)


def test_runtime_surface_mounts_layer_80_revocation_carrier() -> None:
    surface_api = importlib.import_module(
        "tba_app_backend_core.surfaces.surface_api"
    )
    binding = next(
        item
        for item in surface_api.PUBLIC_PUBLISHER_BINDINGS
        if item["mount_group"] == "revoke"
    )

    assert binding["include"] is include_revocation_endpoint
    assert any(getattr(route, "path", None) == "/revoke" for route in router.routes)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("token_record", "expected"),
    [
        (SimpleNamespace(client_id="client-owner"), True),
        (SimpleNamespace(client_id="client-victim"), False),
        (SimpleNamespace(client_id=None), False),
        (None, False),
    ],
)
async def test_revocation_authority_is_bound_to_stored_client(
    monkeypatch: pytest.MonkeyPatch,
    token_record: object | None,
    expected: bool,
) -> None:
    async def authenticate(
        request,
        form_data,
        db,
        *,
        endpoint_path,
        allowed_auth_methods,
    ):
        assert endpoint_path == "/revoke"
        assert "client_secret_basic" in allowed_auth_methods
        return "client-owner"

    async def get_token_record(token: str):
        assert token == "victim-token"
        return token_record

    monkeypatch.setattr(
        revocation_module,
        "_authenticate_oauth_client",
        authenticate,
    )
    monkeypatch.setattr(
        revocation_module,
        "get_token_record_async",
        get_token_record,
    )
    monkeypatch.setattr(
        revocation_module,
        "runtime_security_profile",
        lambda deployment: SimpleNamespace(
            allowed_client_auth_methods=("client_secret_basic",)
        ),
    )
    monkeypatch.setattr(
        revocation_module,
        "deployment_from_request",
        lambda request, settings: object(),
    )

    authorized = await revocation_module.authorize_revocation_caller(
        SimpleNamespace(),
        {"token": "victim-token"},
        object(),
    )

    assert authorized is expected
