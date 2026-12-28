from __future__ import annotations

from importlib import import_module
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.config.deployment import DEFAULT_VALUES, resolve_deployment
from tba_auth.tables import AuthSession, Client, Consent, Tenant, User
from tba_provider_identity_jose.key_management import hash_pw
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher
from tba_contracts_identity.account_self_service import AccountPrincipal

my_account_package = import_module("tba_app_backend_my_account")
PRODUCT_SURFACE = my_account_package.PRODUCT_SURFACE
MY_ACCOUNT_BACKEND_APP_CONTRACT = my_account_package.MY_ACCOUNT_BACKEND_APP_CONTRACT
build_app = my_account_package.build_app

account_session_module = import_module("tba_app_backend_my_account.sessions")
account_consent_module = import_module("tba_app_backend_my_account.consents")
account_user_module = import_module("tba_app_backend_my_account.profiles")
account_common_module = import_module("tba_app_backend_my_account.common")
account_service_module = import_module("tba_server_identity.account_self_service")
auth_module = import_module("tba_server_identity.security.auth")


def _settings() -> SimpleNamespace:
    values = dict(DEFAULT_VALUES)
    values.update(
        deployment_profile="production",
        issuer="http://localhost:8019",
        protected_resource_identifier="http://localhost:8019/resource",
        require_tls=False,
        session_cookie_force_secure=False,
    )
    return SimpleNamespace(**values)


async def _tenant(db: AsyncSession, label: str, row_id) -> Tenant:
    suffix = uuid4().hex[:8]
    row = Tenant(
        slug=f"{label}-{suffix}",
        name=f"{label.title()} Tenant",
        email=f"{label}-{suffix}@example.test",
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


async def _user(db: AsyncSession, tenant_id, username: str, row_id) -> User:
    row = User(
        tenant_id=tenant_id,
        username=username,
        email=f"{username}@example.test",
        password_hash=hash_pw("CurrentPass123!"),
        is_active=True,
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


async def _client(db: AsyncSession, tenant_id, row_id) -> Client:
    row = Client(
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("client-secret"),
        redirect_uris="https://client.example/callback",
        grant_types="authorization_code",
        response_types="code",
        is_active=True,
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


def test_my_account_contract_matches_product_surface_registry() -> None:
    deployment = resolve_deployment(
        profile="production", product_surface=PRODUCT_SURFACE
    )

    assert PRODUCT_SURFACE == "my-account-app"
    assert MY_ACCOUNT_BACKEND_APP_CONTRACT.product_surface == PRODUCT_SURFACE
    assert MY_ACCOUNT_BACKEND_APP_CONTRACT.intended_uix == "@tbauth/ui-my-account"
    assert deployment.plugin_mode == "public-only"
    assert deployment.surface_enabled("public-rest")
    assert not deployment.surface_enabled("admin-rest")
    for capability in MY_ACCOUNT_BACKEND_APP_CONTRACT.baseline_capabilities:
        if capability == "rest-only":
            continue
        assert deployment.capability_enabled(capability), capability


@pytest.mark.asyncio
async def test_my_account_accepts_an_embedding_app_principal_provider() -> None:
    expected = AccountPrincipal(identity_id=str(uuid4()), tenant_id=str(uuid4()))
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                tba_auth_account_principal_provider=lambda _request: expected
            )
        ),
        headers={},
    )

    actual = await account_common_module.current_principal_dependency(
        request, db=object()
    )

    assert actual is expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "expected_scope"),
    (
        ("GET", "account:read"),
        ("PATCH", "account:write"),
        ("DELETE", "account:write"),
    ),
)
async def test_my_account_dependency_requires_method_scope(
    method: str, expected_scope: str
) -> None:
    expected = AccountPrincipal(identity_id=str(uuid4()), tenant_id=str(uuid4()))
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace()),
        headers={"Authorization": "Bearer access-token"},
        method=method,
        scope={"method": method},
    )

    with patch.object(
        account_common_module,
        "current_account_principal",
        AsyncMock(return_value=expected),
    ) as resolver:
        actual = await account_common_module.current_principal_dependency(
            request, db=object()
        )

    assert actual is expected
    assert resolver.await_args.kwargs["required_scopes"] == frozenset({expected_scope})


@pytest.mark.asyncio
async def test_account_principal_binds_tokens_to_my_account_deployment() -> None:
    deployment = resolve_deployment(
        _settings(), profile="production", product_surface=PRODUCT_SURFACE
    )
    request = SimpleNamespace(scope={"tba_auth_deployment": deployment})
    expected = SimpleNamespace(id=uuid4(), tenant_id=uuid4())
    db = object()

    with patch.object(
        auth_module,
        "resolve_current_principal",
        AsyncMock(return_value=expected),
    ) as resolver:
        principal = await account_service_module.current_account_principal(
            request,
            authorization="Bearer access-token",
            required_scopes=frozenset({"account:read"}),
            db=db,
        )

    assert principal == AccountPrincipal(str(expected.id), str(expected.tenant_id))
    assert resolver.await_args.kwargs == {
        "authorization": "Bearer access-token",
        "api_key": None,
        "dpop": None,
        "db": db,
        "expected_token_audience": deployment.protected_resource_identifier,
        "expected_token_issuer": deployment.issuer,
        "required_token_type": "access",
        "required_token_scopes": frozenset({"account:read"}),
        "require_token_tenant_match": True,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("credential", ("api_key", "browser_session"))
async def test_my_account_token_policy_preserves_non_bearer_principals(
    credential: str,
) -> None:
    principal = SimpleNamespace(id=uuid4(), tenant_id=uuid4())
    request = SimpleNamespace(headers={}, scope={}, state=SimpleNamespace())
    api_key_user = principal if credential == "api_key" else None
    browser_user = principal if credential == "browser_session" else None

    with (
        patch.object(
            auth_module,
            "_user_from_api_key",
            AsyncMock(return_value=api_key_user),
        ),
        patch.object(
            auth_module,
            "_user_from_browser_session",
            AsyncMock(return_value=browser_user),
        ),
        patch.object(
            auth_module,
            "extract_bearer_token",
            AsyncMock(return_value=None),
        ) as extract_bearer,
    ):
        result = await auth_module.resolve_current_principal(
            request,
            authorization="",
            api_key="api-key" if credential == "api_key" else None,
            dpop=None,
            db=object(),
            expected_token_audience="https://account.example.test",
            expected_token_issuer="https://issuer.example.test",
            required_token_type="access",
            required_token_scopes=frozenset({"account:read"}),
            require_token_tenant_match=True,
        )

    assert result is principal
    extract_bearer.assert_not_awaited()


async def _resolve_bearer_claims(claims: dict[str, object]):
    user = SimpleNamespace(id=uuid4(), tenant_id=uuid4())
    claims = {
        "sub": str(user.id),
        "tid": str(user.tenant_id),
        "typ": "access",
        "scope": "account:read",
        **claims,
    }
    request = SimpleNamespace(headers={}, scope={}, state=SimpleNamespace())
    coder = SimpleNamespace(async_decode=AsyncMock(return_value=claims))
    user_lookup = AsyncMock(return_value=user)
    patches = (
        patch.object(auth_module, "_user_from_api_key", AsyncMock(return_value=None)),
        patch.object(auth_module, "_user_from_browser_session", AsyncMock(return_value=None)),
        patch.object(auth_module, "extract_bearer_token", AsyncMock(return_value="token")),
        patch.object(auth_module, "_get_jwt_coder", AsyncMock(return_value=coder)),
        patch.object(auth_module, "first_user_by_filters", user_lookup),
        patch.object(auth_module, "presented_certificate_thumbprint", return_value=None),
        patch.object(auth_module, "verify_access_token_sender_constraint_async"),
    )
    for active_patch in patches:
        active_patch.start()
    try:
        result = await auth_module.resolve_current_principal(
            request,
            authorization="Bearer token",
            api_key=None,
            dpop=None,
            db=object(),
            expected_token_audience="https://account.example.test",
            expected_token_issuer="https://issuer.example.test",
            required_token_type="access",
            required_token_scopes=frozenset({"account:read"}),
            require_token_tenant_match=True,
        )
    finally:
        for active_patch in reversed(patches):
            active_patch.stop()
    return result, user, coder, user_lookup


@pytest.mark.asyncio
async def test_my_account_accepts_bound_access_token() -> None:
    result, user, coder, user_lookup = await _resolve_bearer_claims({})

    assert result is user
    assert user_lookup.await_args.args[1] == {
        "id": str(user.id),
        "tenant_id": str(user.tenant_id),
        "is_active": True,
    }
    coder.async_decode.assert_awaited_once_with(
        "token",
        cert_thumbprint=None,
        audience="https://account.example.test",
        issuer="https://issuer.example.test",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("claims", "expected_status"),
    (
        ({"typ": "id"}, 401),
        ({"typ": "refresh"}, 401),
        ({"scope": "openid profile"}, 403),
        ({"tid": "another-tenant"}, 401),
    ),
)
async def test_my_account_rejects_confused_bearer_tokens(
    claims: dict[str, object], expected_status: int
) -> None:
    with pytest.raises(Exception) as rejected:
        await _resolve_bearer_claims(claims)

    assert getattr(rejected.value, "status_code", None) == expected_status


def test_my_account_build_app_uses_environment_backed_default_settings() -> None:
    with patch.dict(
        "os.environ",
        {
            "AUTHN_ISSUER": "http://localhost:8019",
            "TBA_AUTH_PROFILE": "production",
            "TBA_AUTH_REQUIRE_TLS": "false",
        },
    ):
        built = build_app()

    assert built.deployment.issuer == "http://localhost:8019"
    assert built.deployment.product_surface == PRODUCT_SURFACE
    assert built.settings_obj.require_tls is False


@pytest.mark.asyncio
async def test_my_account_openapi_is_current_subject_only() -> None:
    my_account_app = build_app(_settings())

    async with AsyncClient(
        transport=ASGITransport(app=my_account_app), base_url="http://test"
    ) as client:
        openapi_response = await client.get("/openapi.json")
        anonymous = await client.get("/account/profile")
        rpc = await client.post("/rpc", json={})

    assert openapi_response.status_code == 200
    assert anonymous.status_code == 401
    assert rpc.status_code == 404
    paths = openapi_response.json()["paths"]
    assert "/account/profile" in paths
    assert "/account/sessions" in paths
    assert "/account/sessions/{session_id}" in paths
    assert "/account/authorized-apps" in paths
    assert "/account/authorized-apps/{client_id}" in paths
    assert "/account/consents" in paths
    assert "/account/consents/{consent_id}" in paths
    assert "/account/password/change" in paths
    for forbidden in (
        "/admin/tenant",
        "/admin/identity",
        "/tenant",
        "/user",
        "/client",
        "/service",
        "/authsession",
        "/login",
        "/authorize",
        "/token",
        "/register",
        "/introspect",
    ):
        assert forbidden not in paths
    for operation in paths["/account/profile"].values():
        assert operation["tags"] == ["My Account"]


@pytest.mark.asyncio
async def test_my_account_cors_allows_uix_origin_on_error_responses() -> None:
    my_account_app = build_app(_settings())

    async with AsyncClient(
        transport=ASGITransport(app=my_account_app), base_url="http://test"
    ) as client:
        preflight = await client.options(
            "/account/profile",
            headers={
                "origin": "http://localhost:3019",
                "access-control-request-method": "GET",
            },
        )
        anonymous = await client.get(
            "/account/profile",
            headers={"origin": "http://localhost:3019"},
        )

    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:3019"
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert anonymous.status_code == 401
    assert anonymous.headers["access-control-allow-origin"] == "http://localhost:3019"
    assert anonymous.headers["access-control-allow-credentials"] == "true"


@pytest.mark.asyncio
async def test_my_account_handlers_are_current_subject_scoped(
    db_session: AsyncSession,
) -> None:
    tenant_id = uuid4()
    alice_id = uuid4()
    bob_id = uuid4()
    client_id = uuid4()
    await _tenant(db_session, "my-account", tenant_id)
    await _user(db_session, tenant_id, "alice-account", alice_id)
    await _user(db_session, tenant_id, "bob-account", bob_id)
    await _client(db_session, tenant_id, client_id)
    alice_session_id = uuid4()
    bob_session_id = uuid4()
    alice_consent_id = uuid4()
    bob_consent_id = uuid4()
    alice_session = AuthSession(
        tenant_id=tenant_id,
        user_id=alice_id,
        username="alice-account",
        session_state="active",
    )
    alice_session.id = alice_session_id
    bob_session = AuthSession(
        tenant_id=tenant_id,
        user_id=bob_id,
        username="bob-account",
        session_state="active",
    )
    bob_session.id = bob_session_id
    alice_consent = Consent(
        tenant_id=tenant_id,
        user_id=alice_id,
        client_id=client_id,
        scope="openid profile",
        state="active",
    )
    alice_consent.id = alice_consent_id
    bob_consent = Consent(
        tenant_id=tenant_id,
        user_id=bob_id,
        client_id=client_id,
        scope="openid email",
        state="active",
    )
    bob_consent.id = bob_consent_id
    db_session.add_all([alice_session, bob_session, alice_consent, bob_consent])
    await db_session.commit()
    current_alice = SimpleNamespace(id=alice_id, tenant_id=tenant_id)

    profile = await account_user_module.get_account_profile(
        current_user=current_alice,
        db=db_session,
    )
    sessions = await account_session_module.list_account_sessions(
        current_user=current_alice,
        db=db_session,
    )
    consents = await account_consent_module.list_account_consents(
        current_user=current_alice,
        db=db_session,
    )
    apps = await account_consent_module.list_account_authorized_apps(
        current_user=current_alice,
        db=db_session,
    )

    assert profile.id == str(alice_id)
    assert {item.id for item in sessions} == {str(alice_session_id)}
    assert {item.id for item in consents} == {alice_consent_id}
    assert {item.client_id for item in apps} == {client_id}

    with pytest.raises(Exception) as missing_session:
        await account_session_module.revoke_account_session(
            str(bob_session_id),
            current_user=current_alice,
            db=db_session,
        )
    assert getattr(missing_session.value, "status_code", None) == 404

    with pytest.raises(Exception) as missing_consent:
        await account_consent_module.revoke_account_consent(
            str(bob_consent_id),
            current_user=current_alice,
            db=db_session,
        )
    assert getattr(missing_consent.value, "status_code", None) == 404

    revoked = await account_session_module.revoke_account_session(
        str(alice_session_id),
        current_user=current_alice,
        db=db_session,
    )
    revoked_consent = await account_consent_module.revoke_account_consent(
        str(alice_consent_id),
        current_user=current_alice,
        db=db_session,
    )

    assert revoked.status == "revoked"
    assert revoked_consent.state == "revoked"


@pytest.mark.asyncio
async def test_my_account_password_change_uses_secret_provider(
    db_session: AsyncSession,
) -> None:
    tenant_id = uuid4()
    user_id = uuid4()
    await _tenant(db_session, "password-change", tenant_id)
    await _user(db_session, tenant_id, "password-account", user_id)
    current_user = SimpleNamespace(id=user_id, tenant_id=tenant_id)

    with pytest.raises(Exception) as invalid:
        await account_user_module.change_account_password(
            payload=account_user_module.MyAccountPasswordChangeIn(
                current_password="WrongPass123!",
                new_password="ReplacementPass123!",
            ),
            current_user=current_user,
            db=db_session,
        )
    assert getattr(invalid.value, "status_code", None) == 400

    changed = await account_user_module.change_account_password(
        payload=account_user_module.MyAccountPasswordChangeIn(
            current_password="CurrentPass123!",
            new_password="ReplacementPass123!",
        ),
        current_user=current_user,
        db=db_session,
    )
    db_session.expire_all()
    row = await db_session.get(User, user_id)

    assert changed.status == "changed"
    assert row is not None
    assert BcryptSecretHasher().verify_secret(
        "ReplacementPass123!",
        row.password_hash,
    ).verified
