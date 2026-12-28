from __future__ import annotations

import importlib
import importlib.util

import pytest


def test_executable_metadata_publishers_live_above_storage() -> None:
    assert importlib.util.find_spec("tba_runtime_identity_storage.metadata") is None
    old_modules = (
        "tba_storage_core.tables.realm._oidc_discovery",
        "tba_storage_core.tables.realm._oauth_authorization_server_metadata",
        "tba_storage_core.tables.token_record._protected_resource_metadata",
        "tba_storage_core.tables.token_record._resource_validation_metadata",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    oidc_surface = importlib.import_module(
        "tba_app_backend_core.surfaces.oidc_discovery_surface"
    )
    assert oidc_surface.include_openid_configuration.__module__ == (
        "tba_app_backend_core.surfaces.oidc_discovery_surface"
    )
    rfc8414_surface = importlib.import_module(
        "tba_app_backend_core.surfaces.authorization_server_metadata_surface"
    )
    assert rfc8414_surface.include_rfc8414.__module__ == (
        "tba_app_backend_core.surfaces.authorization_server_metadata_surface"
    )
    rfc9728_surface = importlib.import_module(
        "tba_app_backend_core.surfaces.protected_resource_metadata_surface"
    )
    assert rfc9728_surface.include_rfc9728.__module__ == (
        "tba_app_backend_core.surfaces.protected_resource_metadata_surface"
    )
    resource_validation_surface = importlib.import_module(
        "tba_app_backend_core.surfaces.resource_validation_metadata_surface"
    )
    assert resource_validation_surface.include_resource_validation_metadata.__module__ == (
        "tba_app_backend_core.surfaces.resource_validation_metadata_surface"
    )


def test_executable_revocation_publisher_lives_above_storage() -> None:
    assert importlib.util.find_spec("tba_storage_core.tables.revoked_token._route") is None
    assert importlib.util.find_spec("tba_storage_core.tables.revoked_token._op") is None

    runtime = importlib.import_module("tba_runtime_identity_storage.revocation")
    carrier = importlib.import_module("tba_app_backend_core.surfaces.revocation_surface")
    lifecycle = importlib.import_module("tba_runtime_identity_storage.token_lifecycle")
    storage = importlib.import_module("tba_storage_core.tables.revoked_token")

    assert not hasattr(runtime, "api")
    assert not hasattr(runtime, "router")
    assert not hasattr(runtime, "include_revocation_endpoint")
    assert carrier.include_revocation_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.revocation_surface"
    )
    assert importlib.util.find_spec("tba_storage_core.tables.revoked_token._ops") is None
    assert runtime.revoke_token_async is lifecycle.revoke_token_async
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")


def test_executable_par_publisher_lives_above_storage() -> None:
    assert importlib.util.find_spec("tba_storage_core.tables.pushed_authorization_request._op") is None

    assert importlib.util.find_spec("tba_runtime_identity_storage.par") is None
    runtime = importlib.import_module("tba_app_backend_core.surfaces.par_surface")
    carrier = importlib.import_module("tba_router_oauth_pushed_authorization_request")
    storage = importlib.import_module("tba_storage_core.tables.pushed_authorization_request")

    assert runtime.include_par_endpoint.__module__ == "tba_app_backend_core.surfaces.par_surface"
    assert carrier.build_pushed_authorization_router.__module__ == (
        "tba_router_oauth_pushed_authorization_request.binding"
    )
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")


def test_executable_device_authorization_publisher_lives_above_storage() -> None:
    assert importlib.util.find_spec("tba_storage_core.tables.device_code._op") is None

    runtime = importlib.import_module(
        "tba_app_backend_core.surfaces.device_authorization_surface"
    )
    storage = importlib.import_module("tba_storage_core.tables.device_code")

    assert runtime.api is runtime.router
    assert runtime.include_device_authorization_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.device_authorization_surface"
    )
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(
            "tba_runtime_identity_storage.device_authorization"
        )
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")


def test_executable_logout_publisher_lives_above_storage() -> None:
    assert importlib.util.find_spec("tba_storage_core.tables.logout_state._op") is None

    runtime = importlib.import_module("tba_app_backend_core.surfaces.logout_surface")
    storage = importlib.import_module("tba_storage_core.tables.logout_state")

    assert runtime.api is runtime.router
    assert runtime.include_logout_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.logout_surface"
    )
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("tba_runtime_identity_storage.logout")
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")


def test_executable_client_registration_publisher_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.tables.client_registration._op",
        "tba_storage_core.tables.client_registration._endpoint",
        "tba_storage_core.tables.client_registration._route_op",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    runtime = importlib.import_module("tba_app_backend_core.surfaces.client_registration_surface")
    storage = importlib.import_module("tba_storage_core.tables.client_registration")

    assert not hasattr(runtime, "api")
    carrier = importlib.import_module("tba_router_oauth_registration")
    assert callable(carrier.build_client_registration_router)
    assert runtime.include_client_registration_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.client_registration_surface"
    )
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")


def test_executable_token_exchange_publisher_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.tables.token_record._token_exchange",
        "tba_storage_core.tables.token_record._token_exchange_endpoint",
        "tba_runtime_identity_storage.token_exchange",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    runtime = importlib.import_module("tba_app_backend_core.surfaces.token_exchange_surface")
    storage = importlib.import_module("tba_storage_core.tables.token_record")

    assert runtime.api is runtime.router
    assert runtime.include_token_exchange_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.token_exchange_surface"
    )
    assert not hasattr(storage, "token_exchange")


def test_executable_userinfo_publisher_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.tables.user._oidc_userinfo",
        "tba_storage_core.tables.user._oidc_userinfo_top",
        "tba_storage_core.tables.user._rp_userinfo_client",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    runtime = importlib.import_module("tba_app_backend_core.surfaces.userinfo_surface")
    storage = importlib.import_module("tba_storage_core.tables.user")

    assert runtime.api is runtime.router
    assert runtime.include_oidc_userinfo.__module__ == (
        "tba_app_backend_core.surfaces.userinfo_surface"
    )
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("tba_runtime_identity_storage.userinfo")
    assert not hasattr(storage, "api")
    assert not hasattr(storage, "router")
    assert not hasattr(storage, "userinfo")


def test_executable_introspection_publisher_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.tables.token_record._op",
        "tba_storage_core.tables.token_record._introspection",
        "tba_storage_core.tables.token_record._introspection_store",
        "tba_storage_core.tables.token_record._lifecycle",
        "tba_storage_core.tables.token_record._endpoint",
        "tba_storage_core.tables.token_record._route",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    runtime = importlib.import_module("tba_runtime_identity_storage.introspection")
    carrier = importlib.import_module("tba_app_backend_core.surfaces.introspection_surface")
    storage = importlib.import_module("tba_storage_core.tables.token_record")

    assert not hasattr(runtime, "api")
    assert not hasattr(runtime, "router")
    assert not hasattr(runtime, "include_introspection_endpoint")
    assert carrier.include_introspection_endpoint.__module__ == (
        "tba_app_backend_core.surfaces.introspection_surface"
    )
    assert importlib.util.find_spec("tba_storage_core.tables.token_record._ops") is None
    assert runtime.introspect_token_async.__module__ == (
        "tba_runtime_identity_storage.token_lifecycle"
    )
    assert not hasattr(storage, "introspect")
    assert not hasattr(storage, "include_introspection_endpoint")


def test_executable_auth_flow_composition_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.tables.auth_code._authz_surface",
        "tba_storage_core.tables.auth_code._auth_flows",
        "tba_storage_core.tables.auth_code._oidc_route",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    authz_surface = importlib.import_module("tba_app_backend_core.surfaces.authz_surface")
    auth_flows = importlib.import_module("tba_app_backend_core.surfaces.auth_flows")
    authorization = importlib.import_module(
        "tba_app_backend_core.surfaces.authorization_surface"
    )

    assert not hasattr(authz_surface, "api")
    assert not hasattr(auth_flows, "api")
    assert not hasattr(authorization, "api")
    assert hasattr(authz_surface, "router")
    assert hasattr(auth_flows, "router")
    assert hasattr(authorization, "router")
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("tba_runtime_identity_storage.authorization")


def test_executable_account_surface_composition_lives_above_storage() -> None:
    assert importlib.util.find_spec(
        "tba_storage_core.tables.user._account_surface"
    ) is None

    account_surface = importlib.import_module("tba_app_backend_my_account.routes")

    assert hasattr(account_surface, "router")
    assert not hasattr(account_surface, "api")
