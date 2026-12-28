from __future__ import annotations

import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
PKGS = ROOT / "pkgs"
LARGE_FILE_THRESHOLD = 400


def package_root(name: str) -> Path:
    matches = sorted(PKGS.glob(f"**/{name}/pyproject.toml"))
    assert matches, f"missing package root for {name}"
    return matches[0].parent


def package_src_roots() -> list[Path]:
    return sorted(PKGS.glob("[01]??-*/*/src"))


FACADE_PACKAGE = package_root("tba-auth")
FACADE_ROOT = FACADE_PACKAGE / "src" / "tba_auth"


def test_tba_auth_facade_declares_canonical_runtime_dependencies() -> None:
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib

    metadata = tomllib.loads(
        (FACADE_PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    )

    required = {
        "tba-cli-identity",
        "tba-runtime-identity-administration",
        "tba-runtime-identity-authoring",
        "tba-credentials",
        "tba-provider-identity-jose",
        "tba-protocol-oauth",
        "tba-operator-identity",
        "tba-concrete-authority-graph",
        "tba-concrete-authorization-policy-attributes-mapping",
        "tba-concrete-authorization-policy-combiner-default",
        "tba-concrete-authorization-policy-evaluators-default",
        "tba-concrete-authorization-policy-obligations",
        "tba-concrete-authorization-policy-rules",
        "tba-provider-security-authorization-provenance-builder",
        "tba-runtime-authorization-policy",
        "tba-certification-release",
        "tba-runtime-identity",
        "tba-server-identity",
        "tba-storage-core",
        "tba-runtime-identity-storage",
    }
    for name in required:
        manifest = package_root(name) / "pyproject.toml"
        owner = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]
        assert owner["name"] == name
        assert f"{name}=={owner['version']}" in metadata["project"]["dependencies"]


def test_jose_no_longer_owns_protocol_jwt_facades() -> None:
    jose_root = package_root("tba-provider-identity-jose") / "src" / "tba_provider_identity_jose"
    oauth_root = package_root("tba-protocol-oauth") / "src" / "tba_protocol_oauth"
    oidc_root = package_root("tba-protocol-oidc") / "src" / "tba_protocol_oidc"

    assert not (jose_root / "jwtoken.py").exists()
    assert not (jose_root / "jwks_service.py").exists()
    assert not (jose_root / "standards" / "rfc7519.py").exists()
    assert not (jose_root / "standards" / "rfc8725.py").exists()
    assert (oauth_root / "jwtoken.py").exists()
    assert (oauth_root / "standards" / "json_web_token.py").exists()
    assert (oauth_root / "standards" / "jwt_best_practices.py").exists()
    assert (oidc_root / "jwks_service.py").exists()


def test_oauth_standards_use_descriptive_module_names() -> None:
    oauth_standards = (
        package_root("tba-protocol-oauth")
        / "src"
        / "tba_protocol_oauth"
        / "standards"
    )

    descriptive_modules = {
        "bearer_token_usage.py",
        "json_web_token.py",
        "revocation.py",
        "assertion_framework.py",
        "jwt_client_auth.py",
        "dynamic_client_registration.py",
        "client_registration_management.py",
        "authorization_framework.py",
        "token_endpoint.py",
        "proof_key_for_code_exchange.py",
        "introspection.py",
        "native_apps.py",
        "authorization_server_metadata.py",
        "authorization_server_metadata_endpoint.py",
        "legacy_jwt_client_assertions.py",
        "device_authorization.py",
        "token_exchange.py",
        "mutual_tls_client_authentication.py",
        "resource_indicators.py",
        "jwt_best_practices.py",
        "jwt_access_tokens.py",
        "jwt_secured_authorization_requests.py",
        "pushed_authorization_requests.py",
        "issuer_identification.py",
        "rich_authorization_requests.py",
        "oauth_security_bcp.py",
        "protected_resource_metadata.py",
    }
    removed_rfc_modules = {
        "rfc6750.py",
        "rfc7009.py",
        "rfc7519.py",
        "rfc7521.py",
        "rfc7523.py",
        "rfc7591.py",
        "rfc7592.py",
        "rfc6749.py",
        "rfc6749_token.py",
        "rfc7636_pkce.py",
        "rfc9449_dpop.py",
        "rfc7662.py",
        "rfc7662_introspection.py",
        "rfc8252.py",
        "rfc8414.py",
        "rfc8414_metadata.py",
        "rfc8523.py",
        "rfc8628.py",
        "rfc8693.py",
        "rfc8705.py",
        "rfc8707.py",
        "rfc8725.py",
        "rfc9068.py",
        "rfc9101.py",
        "rfc9126.py",
        "rfc9207.py",
        "rfc9396.py",
        "rfc9700.py",
        "rfc9728.py",
    }

    for filename in descriptive_modules:
        assert (oauth_standards / filename).exists()
    for filename in removed_rfc_modules:
        assert not (oauth_standards / filename).exists()


def test_tba_auth_has_no_large_exact_copies_of_split_package_modules() -> None:
    canonical_hashes: dict[str, list[Path]] = {}
    for package_root in package_src_roots():
        if package_root.parent.name == "tba-auth":
            continue
        for path in package_root.rglob("*.py"):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            canonical_hashes.setdefault(digest, []).append(path)

    duplicate_large_files: list[str] = []
    for path in sorted(FACADE_ROOT.rglob("*.py")):
        if len(path.read_text(encoding="utf-8").splitlines()) <= LARGE_FILE_THRESHOLD:
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        matches = canonical_hashes.get(digest, [])
        if matches:
            duplicate_large_files.append(
                f"{path.relative_to(ROOT).as_posix()} duplicates "
                f"{matches[0].relative_to(ROOT).as_posix()}"
            )

    assert duplicate_large_files == []
