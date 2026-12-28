from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from tba_protocol_oauth.schemas import DynamicClientRegistrationIn
import tba_app_backend_core.surfaces.par_surface as par_ops
import tba_app_backend_core.surfaces.client_registration_surface as register_ops
import tba_server_identity.device_authorization_runtime as device_auth_ops


def test_register_client_uses_request_scoped_registration_client_uri(
    monkeypatch,
) -> None:
    tenant_id = uuid4()
    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com",
        flag_enabled=lambda name: name in {"enable_rfc7591", "enable_rfc7592"},
    )

    class _DB:
        def add(self, obj):
            return None

        async def commit(self):
            return None

        async def refresh(self, obj):
            return None

    async def _validated_registration_payload(**kwargs):
        return SimpleNamespace(id=tenant_id), {
            "native_application": False,
            "pkce_required": False,
        }

    async def _authorized_registration_tenant(db, principal):
        return SimpleNamespace(id=tenant_id, slug="tenant-a")

    observed: dict[str, object] = {}

    class _Service:
        async def register(self, request):
            observed["request"] = request
            return SimpleNamespace(
                client_id=request.client_id,
                tenant_id=request.tenant_id,
                registration_id=str(uuid4()),
                redirect_uris=request.redirect_uris,
                grant_types=request.grant_types,
                response_types=request.response_types,
                metadata=request.metadata,
                contacts=request.contacts,
                software_id=request.software_id,
                software_version=request.software_version,
                registration_access_token_hash=(
                    request.registration_access_token_hash
                ),
                registration_client_uri=request.registration_client_uri,
                issued_at=None,
            )

    monkeypatch.setattr(
        register_ops,
        "_deployment",
        lambda request: deployment,
    )
    monkeypatch.setattr(
        register_ops, "_validated_registration_payload", _validated_registration_payload
    )
    monkeypatch.setattr(
        register_ops, "_authorized_registration_tenant", _authorized_registration_tenant
    )
    monkeypatch.setattr(register_ops, "_rfc7591_service", lambda request, db: _Service())
    monkeypatch.setattr(
        register_ops,
        "_registration_response",
        lambda record, **kwargs: {
            "registration_client_uri": record.registration_client_uri
        },
    )
    monkeypatch.setattr(
        register_ops.secrets, "token_urlsafe", lambda length: "token-value"
    )
    monkeypatch.setattr(
        register_ops,
        "runtime_security_profile",
        lambda deployment: SimpleNamespace(
            fapi_mode=False, allowed_client_auth_methods=()
        ),
    )

    payload = DynamicClientRegistrationIn(
        tenant_slug="tenant-a",
        redirect_uris=["https://client.example/callback"],
    )
    result = asyncio.run(
        register_ops.register_client(
            request=SimpleNamespace(
                app=SimpleNamespace(
                    state=SimpleNamespace(tba_auth_deployment=deployment)
                )
            ),
            db=_DB(),
            payload=payload,
            registration_principal=SimpleNamespace(
                tenant_id=tenant_id,
                is_admin=True,
            ),
        )
    )
    assert result["registration_client_uri"].startswith(
        "https://tenant-a.example.com/register/"
    )
    assert observed["request"].registration_client_uri == result[
        "registration_client_uri"
    ]


def test_device_authorization_uses_request_scoped_verification_uri(monkeypatch) -> None:
    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com",
        flag_enabled=lambda name: True,
    )
    client = SimpleNamespace(id=uuid4(), tenant_id=uuid4())

    class _DB:
        pass

    async def _read_record(model, db, ident):
        return client

    async def _create_record(model, db, payload):
        return SimpleNamespace(id=payload.get("device_code"), **payload)

    monkeypatch.setattr(
        device_auth_ops,
        "deployment_from_request",
        lambda request, fallback_settings: deployment,
    )
    monkeypatch.setattr(
        device_auth_ops, "generate_device_code", lambda: "device-code-1"
    )
    monkeypatch.setattr(device_auth_ops, "generate_user_code", lambda: "USER-CODE")
    monkeypatch.setattr(device_auth_ops, "read_record", _read_record)
    monkeypatch.setattr(device_auth_ops, "create_record", _create_record)

    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(tba_auth_deployment=deployment)),
        body=b"client_id=00000000-0000-0000-0000-000000000001&scope=openid",
    )
    result = asyncio.run(
        device_auth_ops.device_authorization_request(request=request, db=_DB())
    )
    assert result["verification_uri"] == "https://tenant-a.example.com/device"
    assert (
        result["verification_uri_complete"]
        == "https://tenant-a.example.com/device?user_code=USER-CODE"
    )


def test_normalized_par_params_uses_request_scoped_issuer_for_request_object_audience(
    monkeypatch,
) -> None:
    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com", flag_enabled=lambda name: True
    )
    observed: dict[str, object] = {}

    async def _parse_request_object(token, **kwargs):
        observed["expected_audience"] = kwargs["expected_audience"]
        return {"client_id": "client-1"}

    monkeypatch.setattr(par_ops, "parse_request_object", _parse_request_object)
    result = asyncio.run(
        par_ops._normalized_par_params(
            {"client_id": "client-1", "request": "signed-request-object"},
            deployment,
        )
    )
    assert result["client_id"] == "client-1"
    assert observed["expected_audience"] == "https://tenant-a.example.com"
