from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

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
