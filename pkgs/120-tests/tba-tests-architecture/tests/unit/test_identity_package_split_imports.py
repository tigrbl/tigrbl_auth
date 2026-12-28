from __future__ import annotations

import importlib
import inspect
import sys
from datetime import timedelta
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib


from tba_tests_identity.identity_packages import (
    PACKAGE_ROOTS,
    DIST_TO_IMPORT_ROOT,
)


ROOT = Path(__file__).resolve().parents[5]
PKGS = ROOT / "pkgs"


DEPRECATED_DIST_NAMES = {
    "tigrbl-authn-credentials",
    "tigrbl-auth-protocol-oidc-backchannel-replay-store",
    "tigrbl-authz-policy-invariant-registry",
    "tigrbl-identity-admin-advanced-authenticator-registry",
    "tigrbl-identity-admin-federation-registry",
    "tigrbl-identity-admin-policy-registry",
    "tigrbl-identity-credentials",
    "tigrbl-identity-policy",
    "tigrbl-identity-oauth",
    "tigrbl-identity-oidc",
    "tigrbl-identity-resource-server",
    "tigrbl-identity-rp",
}

def _install_package_src_paths() -> None:
    for src in PKGS.glob("[01]??-*/*/src"):
        value = str(src)
        if value not in sys.path:
            sys.path.append(value)


def _package_path(dist_name: str) -> Path:
    if dist_name in DEPRECATED_DIST_NAMES:
        return next(PKGS.glob(f"9??-deprecated-*/{dist_name}"))
    matches = sorted(PKGS.glob(f"**/{dist_name}/pyproject.toml"))
    assert matches, dist_name
    return matches[0].parent


def test_identity_split_uses_independent_import_roots() -> None:
    assert not (ROOT / "pkgs" / "tba_identity").exists()
    assert not (ROOT / "tba_identity").exists()

    _install_package_src_paths()

    legacy_roots = {path.name for path in PKGS.glob("9??-deprecated-*/*/src/*") if path.is_dir()}
    legacy_roots.update("tba" + name[6:] for name in tuple(legacy_roots) if name.startswith("tigrbl_"))
    for package_root in PACKAGE_ROOTS:
        if package_root in legacy_roots:
            continue
        module = importlib.import_module(package_root)
        assert module.__name__ == package_root


def test_tba_auth_facade_import_root_exists() -> None:
    _install_package_src_paths()

    facade = importlib.import_module("tba_auth")
    assert facade.__name__ == "tba_auth"


def test_split_package_metadata_declares_independent_import_roots() -> None:
    for dist_name, import_root in DIST_TO_IMPORT_ROOT.items():
        package_path = _package_path(dist_name)
        if "-deprecated-" in package_path.parent.name:
            continue
        pyproject = package_path / "pyproject.toml"
        package_root = package_path / "src" / import_root

        assert pyproject.exists(), dist_name
        assert package_root.is_dir(), import_root

        metadata = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        assert metadata["project"]["name"] == dist_name
        assert metadata["tool"]["poetry"]["packages"] == [
            {"include": import_root, "from": "src"}
        ]


def test_workspace_excludes_dnspython() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    assert "dnspython" not in {package["name"] for package in lock["package"]}


def test_oauth_registration_contact_email_validation() -> None:
    from pydantic import ValidationError

    from tba_protocol_oauth.schemas import DynamicClientRegistrationIn

    metadata = {"redirect_uris": ["https://example.com/callback"]}
    model = DynamicClientRegistrationIn(
        **metadata, contacts=["Operations <Ops@EXAMPLE.COM>", "ops@xn--bcher-kva.de"]
    )
    assert model.contacts == ["Ops@example.com", "ops@bücher.de"]
    with pytest.raises(ValidationError, match="invalid email"):
        DynamicClientRegistrationIn(**metadata, contacts=["ops..team@example.com"])


def test_identity_server_declares_tigrbl_framework_dependency() -> None:
    metadata = tomllib.loads(
        (_package_path("tba-server-identity") / "pyproject.toml").read_text(
            encoding="utf-8"
        )
    )

    dependencies = set(metadata["project"].get("dependencies", []))
    assert "tigrbl==0.4.10" in dependencies
    assert "tigrbl-core>=0.4.12,<=0.4.13" in dependencies


def test_oauth_protocol_declares_security_proof_dependencies() -> None:
    metadata = tomllib.loads(
        (_package_path("tba-protocol-oauth") / "pyproject.toml").read_text(
            encoding="utf-8"
        )
    )

    assert not any(
        dependency.startswith("swarmauri_")
        for dependency in metadata["project"].get("dependencies", [])
    )
    name = "tba-provider-security-proof-pkce"
    provider = tomllib.loads((_package_path(name) / "pyproject.toml").read_text(encoding="utf-8"))
    assert f"{name}=={provider['project']['version']}" in metadata["project"]["dependencies"]


def test_runtime_token_service_exports_async_runtime_helper() -> None:
    _install_package_src_paths()

    module = importlib.import_module("tba_runtime_identity.token_service")
    runtime = importlib.import_module("tba_provider_identity_jose.jwt_runtime")

    assert callable(module._svc_async)
    assert callable(runtime._svc_async)
    assert module._svc_async is runtime._svc_async


def test_runtime_token_service_reuses_token_contract_defaults_and_errors() -> None:
    _install_package_src_paths()

    contracts = importlib.import_module("tba_contracts_identity.tokens")
    module = importlib.import_module("tba_runtime_identity.token_service")
    runtime = importlib.import_module("tba_provider_identity_jose.jwt_runtime")
    runtime_source = (
        _package_path("tba-provider-identity-jose")
        / "src"
        / "tba_provider_identity_jose"
        / "jwt_runtime.py"
    ).read_text(encoding="utf-8")

    assert contracts.DEFAULT_ACCESS_TOKEN_TTL == timedelta(minutes=60)
    assert contracts.DEFAULT_REFRESH_TOKEN_TTL == timedelta(days=7)
    assert runtime._ACCESS_TTL is contracts.DEFAULT_ACCESS_TOKEN_TTL
    assert runtime._REFRESH_TTL is contracts.DEFAULT_REFRESH_TOKEN_TTL
    assert module.RefreshTokenError is contracts.RefreshTokenError
    assert module.InvalidRefreshTokenError is contracts.InvalidRefreshTokenError
    assert module.RefreshTokenReuseError is contracts.RefreshTokenReuseError
    assert "class RefreshTokenError" not in runtime_source
    assert "DEFAULT_ACCESS_TOKEN_TTL" in runtime_source


def test_runtime_token_service_uses_provider_jwt_coder() -> None:
    _install_package_src_paths()

    module = importlib.import_module("tba_runtime_identity.token_service")
    coder_module = importlib.import_module("tba_provider_identity_jose.jwt_coder")

    assert inspect.iscoroutinefunction(module.JWTCoder.async_default)
    assert inspect.iscoroutinefunction(coder_module.JWTCoder.async_default)
    assert module.JWTCoder is coder_module.JWTCoder


def test_credentials_facade_does_not_own_token_or_session_service_modules() -> None:
    _install_package_src_paths()

    credentials_root = (
        _package_path("tba-credentials") / "src" / "tba_credentials"
    )

    assert not (credentials_root / "token_service.py").exists()
    assert not (credentials_root / "session_service.py").exists()
    assert not (credentials_root / "_token_service").exists()

    for module_name in (
        "tba_credentials.token_service",
        "tba_credentials.session_service",
        "tba_credentials._token_service",
    ):
        for loaded_name in list(sys.modules):
            if loaded_name == module_name or loaded_name.startswith(f"{module_name}."):
                sys.modules.pop(loaded_name, None)
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(module_name)


def test_jose_token_paths_require_injected_async_revocation_hooks() -> None:
    coder_source = (
        _package_path("tba-provider-identity-jose")
        / "src"
        / "tba_provider_identity_jose"
        / "jwt_coder.py"
    ).read_text(encoding="utf-8")
    runtime_source = (
        _package_path("tba-provider-identity-jose")
        / "src"
        / "tba_provider_identity_jose"
        / "jwt_runtime.py"
    ).read_text(encoding="utf-8")
    token_persistence_source = (
        _package_path("tba-runtime-identity-storage")
        / "src"
        / "tba_runtime_identity_storage"
        / "token_persistence.py"
    ).read_text(encoding="utf-8")
    server_handler_source = (
        _package_path("tba-server-identity")
        / "src"
        / "tba_server_identity"
        / "security"
        / "handler_records.py"
    ).read_text(encoding="utf-8")

    assert "persist_token: bool = True" in coder_source
    assert "register_token" not in coder_source
    assert "revocation_checker: RevocationChecker | None" in coder_source
    assert "self._revocation_checker(token)" in coder_source
    assert 'runtime["is_revoked_async"]' not in coder_source
    assert "standards.introspection" not in runtime_source
    assert "register_token" not in runtime_source
    assert "standards.revocation" not in runtime_source
    assert "normalize_refresh_audience" in token_persistence_source
    assert "persist_token=False" in server_handler_source


def test_oauth_revocation_exports_protocol_service_only() -> None:
    _install_package_src_paths()

    split_module = importlib.import_module(
        "tba_protocol_oauth.standards.revocation"
    )
    runtime_source = (
        _package_path("tba-provider-identity-jose")
        / "src"
        / "tba_provider_identity_jose"
        / "jwt_runtime.py"
    ).read_text(encoding="utf-8")

    assert hasattr(split_module, "RFC7009RevocationService")
    assert not hasattr(split_module, "revoke_token_async")
    assert not hasattr(split_module, "is_revoked_async")
    assert not hasattr(split_module, "reset_revocations_async")
    assert "standards.revocation" not in runtime_source
    assert "is_revoked_async" not in runtime_source


def test_oauth_introspection_exports_protocol_service_only() -> None:
    _install_package_src_paths()

    split_module = importlib.import_module(
        "tba_protocol_oauth.standards.introspection"
    )
    runtime_source = (
        _package_path("tba-provider-identity-jose")
        / "src"
        / "tba_provider_identity_jose"
        / "jwt_runtime.py"
    ).read_text(encoding="utf-8")

    assert hasattr(split_module, "RFC7662IntrospectionService")
    assert not hasattr(split_module, "register_token_async")
    assert not hasattr(split_module, "introspect_token_async")
    assert not hasattr(split_module, "reset_tokens_async")
    assert "standards.introspection" not in runtime_source
    assert "register_token" not in runtime_source


def test_oidc_backchannel_logout_uses_storage_replay_table() -> None:
    _install_package_src_paths()

    backchannel_logout = importlib.import_module(
        "tba_protocol_oidc.standards.backchannel_logout"
    )
    tables = importlib.import_module("tba_storage_core.tables")
    source = (
        _package_path("tba-protocol-oidc")
        / "src"
        / "tba_protocol_oidc"
        / "standards"
        / "backchannel_logout.py"
    ).read_text(encoding="utf-8")

    assert backchannel_logout.replay_store_snapshot() == {
        "replay_store": "table:BackchannelLogoutReplay"
    }
    assert (
        tables.TABLE_MODEL_BY_NAME["BackchannelLogoutReplay"]
        is tables.BackchannelLogoutReplay
    )
    assert "BackchannelLogoutReplay.handlers.register" not in source
    persistence_source = (
        _package_path("tba-runtime-identity-storage")
        / "src"
        / "tba_runtime_identity_storage"
        / "oidc_persistence.py"
    ).read_text(encoding="utf-8")
    assert "register_backchannel_logout_replay" in persistence_source
    assert "BackchannelLogoutReplay.handlers.register" not in persistence_source
    assert "_REPLAY_STORE" not in source
    assert "tigrbl_auth_protocol_oidc_backchannel_replay_store" not in source


def test_authorize_routes_use_opaque_browser_session_resolver() -> None:
    route_paths = {
        "protocol": _package_path("tba-protocol-oidc")
        / "src"
        / "tba_protocol_oidc"
        / "router.py",
        "protocol_op": _package_path("tba-protocol-oauth")
        / "src"
        / "tba_protocol_oauth"
        / "ops"
        / "authorize.py",
        "storage_authorize_ops": _package_path("tba-storage-core")
        / "src"
        / "tba_storage_core"
        / "tables"
        / "auth_code"
        / "_ops.py",
        "runtime_authorization": _package_path("tba-server-identity")
        / "src"
        / "tba_server_identity"
        / "authorization_runtime.py",
    }

    assert not route_paths["protocol"].exists()
    assert not route_paths["protocol_op"].exists()

    runtime_authorization_source = route_paths["runtime_authorization"].read_text(
        encoding="utf-8"
    )

    assert not route_paths["storage_authorize_ops"].exists()
    assert "authorize_request" in runtime_authorization_source
    assert "resolve_browser_session_record" in runtime_authorization_source
    assert "deployment_from_request(request, settings)" in runtime_authorization_source
    assert "await resolve_browser_session(request)" not in runtime_authorization_source
    assert 'request.cookies.get("sid")' not in runtime_authorization_source
    assert "UUID(sid)" not in runtime_authorization_source
