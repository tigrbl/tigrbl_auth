from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from tba_protocol_oauth.schemas import DynamicClientRegistrationIn
import tba_app_backend_core.surfaces.par_surface as par_ops
import tba_app_backend_core.surfaces.client_registration_surface as register_ops
import tba_server_identity.device_authorization_runtime as device_auth_ops
import tba_server_identity.logout_runtime as logout_ops
import tba_runtime_identity_storage.session_service as session_service
from tba_protocol_oidc.standards import rp_initiated_logout as rp_logout
from tba_protocol_oidc.standards.session_mgmt import (
    compute_session_state,
    session_state_for_client,
)


def test_session_state_hash_changes_with_effective_issuer() -> None:
    session_id = uuid4()
    tenant_state = compute_session_state(
        client_id="client-1",
        redirect_uri="https://rp.example/callback",
        session_id=session_id,
        salt="salt-a",
        issuer="https://tenant-a.example.com",
    )
    other_tenant_state = compute_session_state(
        client_id="client-1",
        redirect_uri="https://rp.example/callback",
        session_id=session_id,
        salt="salt-a",
        issuer="https://tenant-b.example.com",
    )
    assert tenant_state != other_tenant_state


def test_session_state_for_client_uses_request_scoped_deployment_issuer() -> None:
    session_row = SimpleNamespace(id=uuid4(), session_state_salt="salt-z")
    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com",
        flag_enabled=lambda name: name == "enable_oidc_session_management",
    )
    result = session_state_for_client(
        session_row,
        client_id="client-1",
        redirect_uri="https://rp.example/callback",
        deployment=deployment,
    )
    expected = compute_session_state(
        client_id="client-1",
        redirect_uri="https://rp.example/callback",
        session_id=session_row.id,
        salt="salt-z",
        issuer="https://tenant-a.example.com",
    )
    assert result == expected


def test_build_logout_plan_uses_deployment_issuer_for_fanout(monkeypatch) -> None:
    session_row = SimpleNamespace(id=uuid4(), user_id=uuid4())
    logout_row = SimpleNamespace(
        id=uuid4(),
        logout_metadata={},
        frontchannel_required=True,
        backchannel_required=True,
    )
    observed: dict[str, object] = {}

    class _Persistence:
        async def get_latest_logout_for_session_async(self, session_id):
            assert session_id == session_row.id
            return None

        async def terminate_session_async(self, session_id, **kwargs):
            assert session_id == session_row.id
            return logout_row

        async def get_client_registration_async(self, client_id):
            return SimpleNamespace(registration_metadata={})

        async def update_logout_metadata_async(
            self, logout_id, *, metadata=None, status=None
        ):
            assert logout_id == logout_row.id
            logout_row.logout_metadata = dict(metadata or {})
            return logout_row

    async def _frontchannel_builder(**kwargs):
        observed["front_iss"] = kwargs["iss"]
        return {"delivery": {"status": "pending", "attempts": 0, "max_retries": 3}}

    async def _backchannel_builder(**kwargs):
        observed["back_iss"] = kwargs["iss"]
        return {"delivery": {"status": "pending", "attempts": 0, "max_retries": 3}}

    monkeypatch.setattr(
        logout_ops, "build_frontchannel_descriptor", _frontchannel_builder
    )
    monkeypatch.setattr(
        logout_ops, "build_backchannel_descriptor", _backchannel_builder
    )

    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com",
        flag_enabled=lambda name: True,
    )
    result = asyncio.run(
        logout_ops.build_logout_plan(
            session_row=session_row,
            client_id=uuid4(),
            post_logout_redirect_uri="https://rp.example/logout/callback",
            state="state-1",
            deployment=deployment,
            persistence=_Persistence(),
        )
    )
    assert result is logout_row
    assert observed["front_iss"] == "https://tenant-a.example.com"
    assert observed["back_iss"] == "https://tenant-a.example.com"


def test_logout_request_uses_request_scoped_deployment_for_issuer_binding(
    monkeypatch,
) -> None:
    deployment = SimpleNamespace(
        issuer="https://tenant-a.example.com",
        flag_enabled=lambda name: name == "enable_oidc_rp_initiated_logout",
    )
    session_row = SimpleNamespace(id=uuid4(), tenant_id=uuid4(), user_id=uuid4())
    observed: dict[str, object] = {}

    async def _resolve_browser_session(request, *, deployment=None, db=None):
        observed["session_deployment_issuer"] = getattr(deployment, "issuer", None)
        return session_row

    async def _validate_logout_request(**kwargs):
        observed["validated_issuer"] = kwargs["issuer"]
        return rp_logout.LogoutRequestContext(
            client_id=uuid4(),
            post_logout_redirect_uri=None,
            id_token_hint_claims={"sid": str(session_row.id)},
        )

    async def _build_logout_plan(**kwargs):
        observed["planned_issuer"] = kwargs["deployment"].issuer
        return SimpleNamespace(
            id=uuid4(),
            frontchannel_required=False,
            backchannel_required=False,
            logout_metadata={},
        )

    async def _append_audit_event_async(**kwargs):
        observed["audit_event"] = kwargs["event_type"]

    monkeypatch.setattr(
        logout_ops,
        "deployment_from_request",
        lambda request, fallback_settings: deployment,
    )
    monkeypatch.setattr(logout_ops, "resolve_browser_session", _resolve_browser_session)
    monkeypatch.setattr(logout_ops, "validate_logout_request", _validate_logout_request)
    monkeypatch.setattr(logout_ops, "build_logout_plan", _build_logout_plan)
    monkeypatch.setattr(
        logout_ops, "append_audit_event_async", _append_audit_event_async
    )
    monkeypatch.setattr(
        logout_ops,
        "clear_session_cookie",
        lambda response: response.headers.__setitem__("x-test-cookie-cleared", "1"),
    )

    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(tba_auth_deployment=deployment)),
        query_params={},
        body=b"",
        cookies={},
    )
    response = asyncio.run(logout_ops.logout_request(request=request, db=None))
    assert response.status_code == 200
    assert observed["session_deployment_issuer"] == "https://tenant-a.example.com"
    assert observed["validated_issuer"] == "https://tenant-a.example.com"
    assert observed["planned_issuer"] == "https://tenant-a.example.com"
    assert observed["audit_event"] == "session.logout"
    assert response.headers["x-test-cookie-cleared"] == "1"


def test_logout_wrapper_awaits_async_response_observer(monkeypatch) -> None:
    response = SimpleNamespace(
        body=b"",
        headers={"x-tba-auth-logout-status": "logged_out"},
    )
    observed: dict[str, object] = {}

    async def _logout_request(*, request, db):
        return response

    async def _observe(repo_root, **details):
        observed.update(details)

    monkeypatch.setattr(logout_ops, "logout_request", _logout_request)
    monkeypatch.setattr(session_service, "observe_logout_response_async", _observe)

    result = asyncio.run(logout_ops.logout(object(), object()))

    assert result is response
    assert observed["details"]["status"] == "logged_out"


def test_logout_wrapper_survives_optional_observer_failure(monkeypatch) -> None:
    response = SimpleNamespace(body=b"", headers={})

    async def _logout_request(*, request, db):
        return response

    async def _observe(repo_root, **details):
        raise RuntimeError("operator telemetry unavailable")

    monkeypatch.setattr(logout_ops, "logout_request", _logout_request)
    monkeypatch.setattr(session_service, "observe_logout_response_async", _observe)

    assert asyncio.run(logout_ops.logout(object(), object())) is response


def test_logout_session_resolution_does_not_lock_session_row(monkeypatch) -> None:
    observed: dict[str, object] = {}
    expected = SimpleNamespace(id=uuid4())

    async def _resolve(db, request, *, deployment, update_last_seen=True):
        observed["db"] = db
        observed["request"] = request
        observed["deployment"] = deployment
        observed["update_last_seen"] = update_last_seen
        return expected

    monkeypatch.setattr(logout_ops, "resolve_browser_session_record", _resolve)
    db = object()
    request = object()
    deployment = object()

    result = asyncio.run(
        logout_ops.resolve_browser_session(
            request,
            deployment=deployment,
            db=db,
        )
    )

    assert result is expected
    assert observed == {
        "db": db,
        "request": request,
        "deployment": deployment,
        "update_last_seen": False,
    }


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
