from __future__ import annotations

import importlib

import pytest


def test_realm_admin_routes_live_in_platform_backend_app_package() -> None:
    app_module = importlib.import_module("tba_app_backend_platform_administration.realms")
    storage_module = importlib.import_module("tba_storage_core.tables.realm")
    route_names = {
        "admin_list_realms",
        "admin_create_realm",
        "admin_get_realm",
        "admin_update_realm",
        "admin_delete_realm",
        "admin_list_realm_tenants",
        "admin_create_realm_tenant",
    }

    assert hasattr(app_module, "router")
    assert not hasattr(app_module, "api")
    assert sorted(name for name in route_names if not hasattr(app_module, name)) == []
    assert not hasattr(storage_module, "admin_api")
    assert not hasattr(storage_module, "admin_router")
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module.Realm, name)) == []


def test_tenant_admin_routes_and_dtos_live_in_platform_backend_app_package() -> None:
    runtime_module = importlib.import_module("tba_app_backend_platform_administration.tenants")
    storage_module = importlib.import_module("tba_storage_core.tables.tenant")
    table_class = storage_module.Tenant
    route_names = {
        "admin_list_tenants",
        "admin_create_tenant",
        "admin_update_tenant",
        "admin_delete_tenant",
    }

    assert hasattr(runtime_module, "admin_router")
    assert hasattr(runtime_module, "router")
    assert not hasattr(runtime_module, "api")
    assert not hasattr(storage_module, "admin_api")
    assert not hasattr(storage_module, "admin_router")
    assert sorted(name for name in route_names if not hasattr(runtime_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    assert sorted(name for name in route_names if hasattr(table_class, name)) == []
    for dto_name in {
        "AdminTenantOut",
        "AdminTenantProvisionIn",
        "AdminTenantUpdateIn",
    }:
        assert hasattr(runtime_module, dto_name)
        assert not hasattr(storage_module, dto_name)
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("tba_runtime_identity_storage.tenant_admin")


def test_admin_auth_routes_live_in_server_runtime() -> None:
    runtime_module = importlib.import_module("tba_server_identity.admin_auth")
    storage_module = importlib.import_module("tba_storage_core.tables.user")
    route_names = {
        "admin_change_password",
        "admin_forgot_password",
        "admin_login",
        "admin_login_browser_redirect",
        "admin_logout",
        "admin_reset_password",
        "admin_session",
    }
    assert runtime_module.admin_api is runtime_module.admin_router
    assert not hasattr(storage_module, "admin_api")
    assert not hasattr(storage_module, "admin_router")
    assert sorted(name for name in route_names if not hasattr(runtime_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    for dto_name in {
        "AdminPasswordChangeIn",
        "AdminPasswordResetCompleteIn",
        "AdminPasswordResetRequestIn",
        "AdminSessionOut",
        "CredsIn",
    }:
        assert hasattr(runtime_module, dto_name)
        assert not hasattr(storage_module, dto_name)


def test_identity_admin_routes_live_in_platform_backend_app_package() -> None:
    app_module = importlib.import_module("tba_app_backend_platform_administration.identities")
    storage_module = importlib.import_module("tba_storage_core.tables.user")
    route_names = {
        "admin_list_identities",
        "admin_create_identity",
        "admin_update_identity",
        "admin_delete_identity",
    }

    assert hasattr(app_module, "router")
    assert not hasattr(app_module, "api")
    assert sorted(name for name in route_names if not hasattr(app_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module.User, name)) == []


def test_my_account_profile_routes_live_in_backend_app_package() -> None:
    app_module = importlib.import_module("tba_app_backend_my_account.profiles")
    storage_module = importlib.import_module("tba_storage_core.tables.user")
    route_names = {"get_account_profile", "update_account_profile", "change_account_password"}

    assert hasattr(app_module, "router")
    assert not hasattr(app_module, "api")
    assert sorted(name for name in route_names if not hasattr(app_module, name)) == []
    assert not hasattr(storage_module, "account_api")
    assert not hasattr(storage_module, "account_router")
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    assert sorted(name for name in route_names if hasattr(storage_module.User, name)) == []


def test_my_account_session_routes_live_in_backend_app_package() -> None:
    app_module = importlib.import_module("tba_app_backend_my_account.sessions")
    storage_module = importlib.import_module(
        "tba_storage_core.tables.auth_session"
    )
    table_class = storage_module.AuthSession
    route_names = {"list_account_sessions", "revoke_account_session"}

    assert hasattr(app_module, "router")
    assert not hasattr(app_module, "api")
    assert hasattr(app_module, "MyAccountSessionOut")
    assert sorted(name for name in route_names if not hasattr(app_module, name)) == []
    assert not hasattr(storage_module, "account_api")
    assert not hasattr(storage_module, "account_router")
    assert not hasattr(storage_module, "MyAccountSessionOut")
    assert sorted(name for name in route_names if hasattr(storage_module, name)) == []
    assert sorted(name for name in route_names if hasattr(table_class, name)) == []
