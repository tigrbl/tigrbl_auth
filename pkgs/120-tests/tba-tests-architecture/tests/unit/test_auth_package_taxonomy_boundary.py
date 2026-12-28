from __future__ import annotations

import ast
import importlib
import re
import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[5]
PKGS = ROOT / "pkgs"


COMPAT_TO_PREFERRED = {
    "tigrbl_authn_credentials": "tba_credentials",
    "tigrbl_identity_credentials": "tba_credentials",
    "tigrbl_identity_policy": "tba_runtime_authorization_policy",
    "tigrbl_identity_resource_server": "tba_protocol_oauth_protected_resource",
    "tigrbl_identity_oauth": "tba_protocol_oauth",
    "tigrbl_identity_oidc": "tba_protocol_oidc",
    "tigrbl_identity_rp": "tba_protocol_oidc_relying_party",
}

DIST_TO_IMPORT_ROOT = {
    "tba-credentials": "tba_credentials",
    "tba-router-administration-gate": "tba_router_administration_gate",
    "tba-runtime-authorization-policy": "tba_runtime_authorization_policy",
    "tba-protocol-oauth-protected-resource": "tba_protocol_oauth_protected_resource",
    "tba-provider-authorization-resource-server-verifier": "tba_provider_authorization_resource_server_verifier",
    "tba-provider-security-dpop-cnf-binding-validator": "tba_provider_security_dpop_cnf_binding_validator",
    "tba-provider-security-mtls-cnf-binding-validator": "tba_provider_security_mtls_cnf_binding_validator",
    "tba-capability-protected-resource-authorization": "tba_capability_protected_resource_authorization",
    "tba-provider-token-introspection": "tba_provider_token_introspection",
    "tba-provider-security-token-jwks-cache": "tba_provider_security_token_jwks_cache",
    "tba-protocol-oauth": "tba_protocol_oauth",
    "tba-protocol-oidc": "tba_protocol_oidc",
    "tba-protocol-oidc-relying-party": "tba_protocol_oidc_relying_party",
}

DEPRECATED_DIST_TO_IMPORT_ROOT = {
    "tigrbl-authn-credentials": "tigrbl_authn_credentials",
    "tigrbl-identity-credentials": "tigrbl_identity_credentials",
    "tigrbl-identity-policy": "tigrbl_identity_policy",
    "tigrbl-identity-resource-server": "tigrbl_identity_resource_server",
    "tigrbl-identity-oauth": "tigrbl_identity_oauth",
    "tigrbl-identity-oidc": "tigrbl_identity_oidc",
    "tigrbl-identity-rp": "tigrbl_identity_rp",
}

DEPRECATED_MODULE_CANONICAL_IMPORT_ROOT = {
    "tigrbl_identity_credentials/auth_context.py": "tba_server_identity.security.authn_adapters.context",
    "tigrbl_identity_credentials/adapters/local.py": "tba_server_identity.security.authn_adapters.local",
    "tigrbl_identity_credentials/adapters/remote.py": "tba_server_identity.security.authn_adapters.remote",
    "tigrbl_identity_oauth/ops/device_authorization.py": "tba_app_backend_core.surfaces.device_authorization_surface",
    "tigrbl_identity_oauth/ops/par.py": "tba_app_backend_core.surfaces.par_surface",
    "tigrbl_identity_oauth/ops/register.py": "tba_app_backend_core.surfaces.client_registration_surface",
    "tigrbl_identity_oauth/ops/revoke.py": "tba_runtime_identity_storage.revocation",
    "tigrbl_identity_oauth/ops/token.py": "tba_runtime_identity_storage.token_persistence",
    "tigrbl_identity_oauth/ops/__init__.py": "tba_storage_core.tables",
    "tigrbl_identity_oauth/ops/_register/__init__.py": "tba_app_backend_core.surfaces.client_registration_surface",
    "tigrbl_identity_oauth/ops/_token/__init__.py": "tba_runtime_identity_storage.token_persistence",
    "tigrbl_identity_oauth/ops/authorize.py": "tba_app_backend_core.surfaces.authorization_surface",
    "tigrbl_identity_credentials/authenticators.py": "tba_server_identity.security.auth",
    "tigrbl_identity_credentials/_operator_store.py": "tba_runtime_identity_storage.operator_store",
    "tigrbl_identity_credentials/_token_service/__init__.py": "tba_runtime_identity.token_service",
    "tigrbl_identity_credentials/_token_service/coder.py": "tba_provider_identity_jose.jwt_coder",
    "tigrbl_identity_credentials/_token_service/operator.py": "tba_runtime_identity_storage.session_service",
    "tigrbl_identity_credentials/_token_service/persistence.py": "tba_runtime_identity_storage.token_persistence",
    "tigrbl_identity_credentials/_token_service/runtime.py": "tba_provider_identity_jose.jwt_runtime",
    "tigrbl_identity_credentials/audit_service.py": "tba_runtime_identity_storage.audit",
    "tigrbl_identity_credentials/operator_service.py": "tba_runtime_identity_storage.resource_service",
    "tigrbl_identity_credentials/session_service.py": "tba_runtime_identity_storage.session_service",
    "tigrbl_identity_credentials/token_service.py": "tba_runtime_identity.token_service",
    "tigrbl_identity_oidc/discovery_service.py": "tba_cli_identity.discovery_service",
    "tigrbl_identity_policy/_certification/__init__.py": "tba_certification_release.certification",
    "tigrbl_identity_policy/_certification/authorization.py": "tba_certification_release.certification.authorization",
    "tigrbl_identity_policy/_certification/base.py": "tba_certification_release.certification.base",
    "tigrbl_identity_policy/_certification/crypto.py": "tba_certification_release.certification.crypto",
    "tigrbl_identity_policy/_certification/isolation.py": "tba_certification_release.certification.isolation",
    "tigrbl_identity_policy/_certification/observability.py": "tba_certification_release.certification.observability",
    "tigrbl_identity_policy/_certification/runtime.py": "tba_certification_release.certification.runtime",
    "tigrbl_identity_policy/_release_posture/__init__.py": "tba_certification_release.release_posture",
    "tigrbl_identity_policy/_release_posture/disclosure.py": "tba_certification_release.release_posture.disclosure",
    "tigrbl_identity_policy/_release_posture/models.py": "tba_certification_release.release_posture.models",
    "tigrbl_identity_policy/_release_posture/provenance.py": "tba_certification_release.release_posture.provenance",
    "tigrbl_identity_policy/_release_posture/summary.py": "tba_certification_release.release_posture.summary",
    "tigrbl_identity_policy/_release_posture/transport.py": "tba_certification_release.release_posture.transport",
    "tigrbl_identity_policy/admin_gate.py": "tba_router_administration_gate",
    "tigrbl_identity_policy/_admin_gate/__init__.py": "tba_router_administration_gate",
    "tigrbl_identity_policy/_admin_gate/constants.py": "tba_router_administration_gate",
    "tigrbl_identity_policy/_admin_gate/gate.py": "tba_router_administration_gate",
    "tigrbl_identity_policy/_admin_gate/helpers.py": "tba_router_administration_gate",
    "tigrbl_identity_policy/certification.py": "tba_certification_release.certification",
    "tigrbl_identity_policy/invariants.py": "tba_runtime_authorization_policy",
    "tigrbl_identity_policy/release_posture.py": "tba_certification_release.release_posture",
}

# Retired sources are preserved byte-for-byte in the upstream namespace.
# Translate their historical targets when checking current package ownership.
MIGRATED_ROOTS = {
    "tigrbl_credentials": "tba_credentials",
    "tigrbl_authz_policy": "tba_runtime_authorization_policy",
    "tigrbl_authz_resource_server": "tba_protocol_oauth_protected_resource",
    "tigrbl_auth_protocol_oauth": "tba_protocol_oauth",
    "tigrbl_auth_protocol_oidc": "tba_protocol_oidc",
    "tigrbl_auth_protocol_rp": "tba_protocol_oidc_relying_party",
    "tigrbl_auth_release_certification": "tba_certification_release",
    "tigrbl_identity_storage_runtime": "tba_runtime_identity_storage",
    "tigrbl_auth_router_admin_gate": "tba_router_administration_gate",
    "tigrbl_auth_backend_app_core": "tba_app_backend_core",
    "tigrbl_identity_server": "tba_server_identity",
    "tigrbl_identity_runtime": "tba_runtime_identity",
    "tigrbl_identity_jose": "tba_provider_identity_jose",
    "tigrbl_identity_storage": "tba_storage_core",
    "tigrbl_identity_cli": "tba_cli_identity",
}

CANONICAL_MODULE_RE = re.compile(r'_CANONICAL_MODULE\s*=\s*"([^"]+)"')


def _absolute_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imports.add(node.module.split(".")[0])
    return imports


def _package_path(dist_name: str) -> Path:
    matches = list(PKGS.glob(f"[01]??-*/{dist_name}/pyproject.toml"))
    assert len(matches) == 1, dist_name
    return matches[0].parent


def test_deprecated_taxonomy_roots_reexport_preferred_surfaces(archived_module) -> None:

    for compat_root, preferred_root in COMPAT_TO_PREFERRED.items():
        preferred = importlib.import_module(preferred_root)
        historical = next(old for old, new in MIGRATED_ROOTS.items() if new == preferred_root)
        with pytest.warns(DeprecationWarning):
            compat = archived_module(compat_root, {historical: preferred_root})

        assert set(preferred.__all__) == set(compat.__all__)
        for name in preferred.__all__:
            assert getattr(preferred, name) is getattr(compat, name), (
                preferred_root,
                name,
            )


def test_preferred_taxonomy_package_metadata_is_declared() -> None:
    for dist_name, import_root in DIST_TO_IMPORT_ROOT.items():
        pyproject = _package_path(dist_name) / "pyproject.toml"
        metadata = tomllib.loads(pyproject.read_text(encoding="utf-8"))

        assert metadata["project"]["name"] == dist_name
        assert metadata["tool"]["poetry"]["packages"] == [
            {"include": import_root, "from": "src"}
        ]


def test_deprecated_taxonomy_package_metadata_lives_under_deprecated_folder() -> None:
    for dist_name, import_root in DEPRECATED_DIST_TO_IMPORT_ROOT.items():
        package_path = next(PKGS.glob(f"9??-deprecated-*/{dist_name}"))
        pyproject = package_path / "pyproject.toml"
        metadata = tomllib.loads(pyproject.read_text(encoding="utf-8"))

        assert not (PKGS / dist_name).exists()
        assert metadata["project"]["name"] == dist_name
        assert metadata["tool"]["poetry"]["packages"] == [
            {"include": import_root, "from": "src"}
        ]
        assert (package_path / "src" / import_root).is_dir()


def test_deprecated_taxonomy_roots_delegate_to_preferred_roots() -> None:
    deprecated_imports = set(COMPAT_TO_PREFERRED)
    seen_redirects = set()

    for dist_name, import_root in DEPRECATED_DIST_TO_IMPORT_ROOT.items():
        package_root = next(PKGS.glob(f"9??-deprecated-*/{dist_name}")) / "src" / import_root
        preferred_root = COMPAT_TO_PREFERRED[import_root]
        for path in package_root.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            relative_module = path.relative_to(package_root).as_posix()
            relative_key = f"{import_root}/{relative_module}"
            expected_root = DEPRECATED_MODULE_CANONICAL_IMPORT_ROOT.get(relative_key)
            match = CANONICAL_MODULE_RE.search(text)
            if import_root == "tigrbl_authn_credentials":
                suffix = relative_module.removesuffix(".py").replace("/", ".")
                target = f"tigrbl_credentials.{suffix}".removesuffix(".__init__")
                assert f'from {target} import *' in text or f'_import_module("{target}")' in text, path
                assert _absolute_imports(path) <= {
                    "__future__", "importlib", "warnings", "sys", "tigrbl_credentials"
                }, path
                continue
            assert match, path
            old_root, dot, suffix = match.group(1).partition(".")
            canonical_root = MIGRATED_ROOTS[old_root]
            canonical_module = canonical_root + dot + suffix
            if expected_root is None:
                assert canonical_root == preferred_root, path
            else:
                assert canonical_module == expected_root, path
                seen_redirects.add(relative_key)
            assert old_root not in deprecated_imports, path
            assert canonical_root != "tba_auth", path
            assert _absolute_imports(path) <= {"__future__", "importlib", "warnings"}, path
    assert seen_redirects == set(DEPRECATED_MODULE_CANONICAL_IMPORT_ROOT)


def test_authn_authz_protocol_roots_do_not_import_deprecated_roots() -> None:
    deprecated_imports = {
        path.name for path in PKGS.glob("9??-deprecated-*/*/src/*")
        if (path / "__init__.py").is_file()
    }
    assert set(COMPAT_TO_PREFERRED) <= deprecated_imports

    for dist_name, import_root in DIST_TO_IMPORT_ROOT.items():
        package_root = _package_path(dist_name) / "src" / import_root
        assert (package_root / "__init__.py").is_file(), package_root
        for path in package_root.rglob("*.py"):
            imports = _absolute_imports(path)
            assert "tba_auth" not in imports, path
            assert imports.isdisjoint(deprecated_imports), path
