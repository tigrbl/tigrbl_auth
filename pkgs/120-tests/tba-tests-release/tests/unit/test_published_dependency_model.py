from __future__ import annotations

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from packaging.requirements import Requirement

from tba_auth.cli.reports import _dependency_artifact_paths, generate_state_reports


ROOT = Path(__file__).resolve().parents[5]


def _load_pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _load_package_pyproject(name: str) -> dict:
    matches = sorted((ROOT / "pkgs").glob(f"*/{name}/pyproject.toml"))
    assert len(matches) == 1, name
    return tomllib.loads(matches[0].read_text(encoding="utf-8"))


def test_workspace_dns_dependencies_exclude_dnspython():
    with (ROOT / "uv.lock").open("rb") as lock_file:
        lock = tomllib.load(lock_file)
    packages = {package["name"].casefold() for package in lock["package"]}
    assert "dnspython" not in packages


def _dependency_names(project: dict) -> set[str]:
    names = set()
    for raw in project["dependencies"]:
        requirement = Requirement(raw)
        name = requirement.name
        if name.startswith("tba-"):
            owner = _load_package_pyproject(name)["project"]
            assert owner["name"] == name
            assert raw == f"{name}=={owner['version']}", project["name"]
        names.add(name)
    return names


def _dependencies(name: str) -> set[str]:
    return _dependency_names(_load_package_pyproject(name)["project"])


def test_pyproject_uses_published_pins_and_extras():
    manifest = _load_pyproject()
    project = manifest["project"]
    pins = set(project["dependencies"])
    dependencies = _dependency_names(project)
    extras = project["optional-dependencies"]
    removed_helpers = {
        "tba-runtime-authorization-policy-abac-administrator",
        "tba-runtime-authorization-policy-delegated-administrator",
        "tba-runtime-authorization-policy-engine",
        "tba-runtime-authorization-policy-rbac-administrator",
        "tba-runtime-authorization-policy-service-identity-registry",
        "tba-protocol-oauth-protected-resource-dpop-cnf-binding-validator",
        "tba-protocol-oauth-protected-resource-introspection-client",
        "tba-protocol-oauth-protected-resource-jwks-cache",
        "tba-protocol-oauth-protected-resource-mtls-cnf-binding-validator",
        "tba-protocol-oauth-protected-resource-sender-constraint-validator",
    }

    assert "tigrbl==0.4.10" in pins
    assert "tigrbl-core>=0.4.12,<=0.4.13" in pins
    assert "swarmauri_core" not in dependencies
    assert not any(dependency.startswith(("swarmauri_", "swarmauri-")) for dependency in dependencies)
    assert "swarmauri_tokens_jwt" not in dependencies
    assert "swarmauri_crypto_jwe" not in dependencies
    assert "pqcrypto" not in dependencies
    assert "tba-provider-security-signing-pqc" in dependencies
    assert "tba-provider-authorization-resource-server-verifier" in dependencies
    assert "tba-security-token-verification" not in dependencies
    assert "tba-provider-security-token-jwks-cache" in dependencies
    assert "tba-provider-token-introspection" in dependencies
    assert "tigrbl-security-sender-constraint-validator" not in dependencies
    assert "tba-capability-protected-resource-authorization" in dependencies
    assert "tba-runtime-authorization-policy-concrete" not in dependencies
    assert "tba-identity-concrete" not in dependencies
    assert "tba-concrete-authorization-policy-rules" in dependencies
    assert "tigrbl-identity-identities-concrete" not in dependencies
    assert "tba-concrete-identity-principals" in dependencies
    assert "tigrbl-identity-credentials-concrete" not in dependencies
    assert "tba-credentials" in dependencies
    assert "tba-provider-security-authorization-provenance-builder" in dependencies
    assert dependencies.isdisjoint(removed_helpers)

    assert set(
        {"postgres", "sqlite", "uvicorn", "hypercorn", "tigrcorn", "servers"}
    ) <= set(extras)
    version = _load_package_pyproject("tba-runtime-identity")["project"]["version"]
    for runner in ("uvicorn", "hypercorn", "tigrcorn", "servers"):
        assert extras[runner] == [f"tba-runtime-identity[{runner}]=={version}"]
    assert "sqlalchemy[asyncio]==2.1.10" in pins
    assert "pydantic>=2.12.5,<3" in pins

    runtime_extras = _load_package_pyproject("tba-runtime-identity")["project"][
        "optional-dependencies"
    ]
    assert runtime_extras["uvicorn"] == ["uvicorn[standard]==0.46.0"]
    assert runtime_extras["hypercorn"] == ["hypercorn==0.18.0"]
    assert runtime_extras["tigrcorn"] == ["tigrcorn==0.3.8; python_version >= '3.11'"]
    assert "tigrcorn==0.3.8; python_version >= '3.11'" in runtime_extras["servers"]

    jose_dependencies = _dependencies("tba-provider-identity-jose")
    oidc_dependencies = _dependencies("tba-protocol-oidc")
    facade_dependencies = _dependencies("tba-auth")
    pqc_provider_dependencies = _dependencies("tba-provider-security-signing-pqc")
    admin_gate_dependencies = _dependencies("tigrbl-authz-policy-admin-gate")
    authz_rules_dependencies = _dependencies("tba-concrete-authorization-policy-rules")
    identity_credentials_dependencies = _dependencies("tba-concrete-credential-password")
    identity_identities_dependencies = _dependencies("tba-concrete-identity-principals")
    identity_admin_dependencies = _dependencies("tba-runtime-identity-administration")
    authority_graph_dependencies = _dependencies("tba-durability-authorization-policy-authority-derivation-graph")
    trust_graph_dependencies = _dependencies("tba-durability-identity-administration-trust-federation-graph")
    authz_dependencies = _dependencies("tba-runtime-authorization-policy")
    verifier_dependencies = _dependencies("tba-provider-authorization-resource-server-verifier")
    jwks_cache_dependencies = _dependencies("tba-provider-security-token-jwks-cache")
    introspection_dependencies = _dependencies("tba-provider-token-introspection")
    sender_constraint_dependencies = _dependencies("tigrbl-security-sender-constraint-validator")
    resource_server_dependencies = _dependencies("tba-protocol-oauth-protected-resource")
    storage_dependencies = _dependencies("tba-storage-core")
    storage_runtime_dependencies = _dependencies("tba-runtime-identity-storage")
    operator_dependencies = _dependencies("tba-operator-identity")
    deprecated_policy_dependencies = _dependencies("tigrbl-identity-policy")

    assert "pqcrypto" not in jose_dependencies
    assert "tba-provider-security-signing-pqc" in jose_dependencies
    assert "tigrbl-auth-protocol-oidc-backchannel-replay-store" not in oidc_dependencies
    assert "tba-storage-core" not in oidc_dependencies
    assert "tba-identity-concrete" not in oidc_dependencies
    assert oidc_dependencies.isdisjoint(removed_helpers)
    assert "pqcrypto" not in facade_dependencies
    assert "tba-provider-security-signing-pqc" in facade_dependencies
    assert "tba-durability-authorization-policy-authority-derivation-graph" not in facade_dependencies
    assert "tba-concrete-authority-graph" in facade_dependencies
    assert "tba-runtime-authorization-policy-concrete" not in facade_dependencies
    assert "tba-concrete-authorization-policy-rules" in facade_dependencies
    assert facade_dependencies.isdisjoint(removed_helpers)
    assert "pqcrypto" in pqc_provider_dependencies
    assert "pqcrypto==0.4.0" in _load_package_pyproject("tba-provider-security-signing-pqc")["project"]["dependencies"]
    assert "pqcrypto" not in admin_gate_dependencies
    assert admin_gate_dependencies == {"tigrbl-auth-router-admin-gate"}
    assert "tba-router-administration-gate" in dependencies
    assert "pqcrypto" not in _dependencies("tba-router-administration-gate")
    assert "pqcrypto" not in authz_rules_dependencies
    assert "tba-contracts-identity" in authz_rules_dependencies
    assert "tba-primitives-identity" not in authz_rules_dependencies
    assert "pqcrypto" not in identity_credentials_dependencies
    assert "pqcrypto" not in identity_identities_dependencies
    assert "tba-contracts-identity" in identity_credentials_dependencies
    assert "tba-contracts-identity" in identity_identities_dependencies
    assert "tba-primitives-identity" not in identity_credentials_dependencies
    assert "tba-provider-identity-jose" not in identity_credentials_dependencies
    assert "tigrbl-identity-admin-control-plane" not in identity_admin_dependencies
    assert "tba-capability-administrative-resource" in identity_admin_dependencies
    assert "tba-capability-operator-administration" in identity_admin_dependencies
    assert "tigrbl-identity-admin-advanced-authenticator-registry" not in identity_admin_dependencies
    assert "tigrbl-identity-admin-policy-registry" not in identity_admin_dependencies
    assert "tigrbl-identity-admin-federation-registry" not in identity_admin_dependencies
    assert "tba-durability-authority-graph" in authority_graph_dependencies
    assert "tba-storage-core" not in authority_graph_dependencies
    assert "tba-durability-trust-federation-graph" in trust_graph_dependencies
    assert "tba-storage-core" not in trust_graph_dependencies
    assert "tba-provider-identity-administration-relationship-graph" in identity_admin_dependencies
    assert "tba-provider-identity-jose" not in identity_admin_dependencies
    assert "tba-concrete-jose" in identity_admin_dependencies
    assert "tba-identity-concrete" not in identity_admin_dependencies
    assert "tigrbl-identity-identities-concrete" not in identity_admin_dependencies
    assert "tigrbl-identity-credentials-concrete" not in identity_admin_dependencies
    assert {
        "tba-concrete-device-identity",
        "tba-concrete-workload-identity",
        "tba-concrete-mfa-factor",
        "tba-concrete-passwordless-credential",
        "tba-concrete-webauthn-credential",
    } <= identity_admin_dependencies
    assert identity_admin_dependencies.isdisjoint(removed_helpers)
    assert "pqcrypto" not in authz_dependencies
    assert "tba-runtime-authorization-policy-concrete" not in authz_dependencies
    assert "tba-concrete-authorization-policy-rules" in authz_dependencies
    assert "tba-storage-core" not in authz_dependencies
    assert "tba-runtime-identity" not in authz_dependencies
    assert "tba-capability-access-governance" in authz_dependencies
    assert "tba-capability-policy-administration" in authz_dependencies
    assert "tba-capability-policy-assurance" in authz_dependencies
    assert authz_dependencies.isdisjoint(removed_helpers)
    assert "tba-runtime-authorization-policy" not in storage_dependencies
    assert "tba-protocol-oauth" not in storage_runtime_dependencies
    assert "tba-protocol-oidc" not in storage_runtime_dependencies
    assert "tba-protocol-oauth-protected-resource" not in storage_runtime_dependencies
    assert "tba-runtime-identity" not in storage_runtime_dependencies
    assert "pqcrypto" not in verifier_dependencies
    assert "tba-contracts-identity" in verifier_dependencies
    assert "tba-provider-security-token-jwks-cache" in verifier_dependencies
    assert "tba-provider-token-introspection" in verifier_dependencies
    assert "tba-protocol-oauth-protected-resource" not in verifier_dependencies
    assert "tba-bases-token-introspection" in jwks_cache_dependencies
    assert "tba-bases-token-introspection" in introspection_dependencies
    assert "tba-bases-security-trust-domain" not in jwks_cache_dependencies
    assert "tba-bases-security-trust-domain" not in introspection_dependencies
    assert sender_constraint_dependencies == {"tigrbl-protected-resource-authorization-capability"}
    assert {
        "tba-concrete-dpop-confirmation-binding",
        "tba-concrete-mtls-confirmation-binding",
    } <= _dependencies("tba-capability-protected-resource-authorization")
    assert "tba-security-token-verification" not in resource_server_dependencies
    assert "tba-provider-authorization-resource-server-verifier" in resource_server_dependencies
    assert "tba-capability-protected-resource-authorization" in resource_server_dependencies
    assert resource_server_dependencies.isdisjoint(removed_helpers)
    assert "tba-runtime-authorization-policy" in operator_dependencies
    assert "tba-runtime-authorization-policy-concrete" not in operator_dependencies
    assert operator_dependencies.isdisjoint(removed_helpers)
    assert "tigrbl-authz-policy" in deprecated_policy_dependencies
    assert "tigrbl-authz-policy-invariant-registry" in deprecated_policy_dependencies
    assert "tba-runtime-authorization-policy-concrete" not in deprecated_policy_dependencies
    assert deprecated_policy_dependencies.isdisjoint(removed_helpers)


def test_tba_router_uses_upstream_tigrbl_router():
    import tigrbl

    assert tigrbl.TigrblRouter is not None


def test_tba_router_exposes_upstream_include_tables():
    import tigrbl

    assert callable(getattr(tigrbl.TigrblRouter, "include_tables", None))


def test_deployment_from_options_uses_active_settings_values():
    from tba_auth.cli.artifacts import deployment_from_options

    deployment = deployment_from_options(
        settings_obj=SimpleNamespace(
            issuer="http://localhost:8001",
            protected_resource_identifier="http://localhost:8001/resource",
        ),
        profile="production",
    )

    assert deployment.issuer == "http://localhost:8001"
    assert deployment.protected_resource_identifier == "http://localhost:8001/resource"


def test_workspace_sources_removed_and_provenance_artifacts_exist():
    manifest = _load_pyproject()
    sources = manifest.get("tool", {}).get("uv", {}).get("sources", {})
    assert sources
    for source in sources.values():
        source_path = Path(source["path"])
        assert not source_path.is_absolute()
        assert ".." not in source_path.parts
        assert source_path.parts[0] == "pkgs"
        assert (ROOT / source_path / "pyproject.toml").is_file()

    required = {
        "docker/Dockerfile",
        "uv.lock",
        "pkgs/060-runtime/tba-runtime-identity/pyproject.toml",
        "docs/runbooks/INSTALLATION_PROFILES.md",
        "docs/runbooks/CLEAN_CHECKOUT_REPRO.md",
        ".github/workflows/ci-install-profiles.yml",
        "scripts/verify_clean_room_install_substrate.py",
        "scripts/run_certification_lane.py",
    }
    assert required <= set(_dependency_artifact_paths(ROOT))

    dockerfile = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "./pkgs/" not in dockerfile
    assert "\n    -c " not in dockerfile
    assert '".[sqlite,uvicorn]"' in dockerfile


def test_docker_assets_are_not_published_from_repository_root():
    root_docker_files = [
        path.name
        for path in ROOT.iterdir()
        if path.is_file()
        and (
            path.name == ".dockerignore"
            or path.name.startswith("Dockerfile")
            or path.name.startswith("docker-compose")
            or path.name.startswith("compose.")
        )
    ]

    assert root_docker_files == []

    docker_dir = ROOT / "docker"
    expected = {
        ".dockerignore",
        "Dockerfile",
        "Dockerfile.local-tigrbl",
        "Dockerfile.dev-tigrbl",
        "Dockerfile.dev-public-app",
        "Dockerfile.dev-resource-validation-app",
        "Dockerfile.dev-platform-admin-app",
        "Dockerfile.dev-tenant-admin-app",
        "Dockerfile.dev-developer-app",
        "Dockerfile.dev-my-account-app",
        "Dockerfile.dev-service-admin-app",
        "docker-compose.yml",
        "docker-compose.public-app.yml",
        "docker-compose.resource-validation-app.yml",
        "docker-compose.platform-admin-app.yml",
        "docker-compose.tenant-admin-app.yml",
        "docker-compose.developer-app.yml",
        "docker-compose.my-account-app.yml",
        "docker-compose.service-admin-app.yml",
        "docker-compose.demo-hub-uix.yml",
    }
    assert expected <= {path.name for path in docker_dir.iterdir()}

    root_context_dockerfiles = {
        "Dockerfile",
        "Dockerfile.local-tigrbl",
        "Dockerfile.dev-tigrbl",
        "Dockerfile.dev-public-app",
        "Dockerfile.dev-resource-validation-app",
        "Dockerfile.dev-platform-admin-app",
        "Dockerfile.dev-tenant-admin-app",
        "Dockerfile.dev-developer-app",
        "Dockerfile.dev-my-account-app",
        "Dockerfile.dev-service-admin-app",
    }
    for dockerfile in root_context_dockerfiles:
        assert (docker_dir / f"{dockerfile}.dockerignore").is_file()

    assert (
        ROOT / "pkgs" / "105-ui" / "tba-ui-demo-hub" / "Dockerfile.dockerignore"
    ).is_file()


def test_state_report_tracks_dependency_model_checkpoint():
    payload = generate_state_reports(ROOT)
    summary = payload["current_state"]

    assert summary["workspace_sources_present"] is False
    assert summary["workspace_sources_declared"] is True
    assert summary["first_party_workspace_source_count"] > 0
    assert summary["forbidden_workspace_source_count"] == 0
    assert summary["dependency_source"] == "pyproject.toml"
    assert summary["native_uv_lock_present"] is True
    assert summary["install_profile_workflow_present"] is True
    assert summary["tigrcorn_extra_placeholder"] is False
    assert summary["tigrcorn_pin_committed"] is True
    assert summary["runtime_profile_placeholder_supported_runner_count"] == 0
    assert summary["runtime_profile_declared_ci_install_probe_complete"] is True
    assert summary["install_substrate_report_present"] is True
    assert summary["install_substrate_manifest_passed"] is True
    assert summary["install_substrate_tox_pip_check_complete"] is True
    assert summary["install_substrate_tox_import_probe_complete"] is True
    assert summary["test_extra_present"] is True
    assert isinstance(summary["migration_portability_passed"], bool)
    assert summary["base_dependency_count"] >= 12
    base = _load_pyproject()["project"]["dependencies"]
    bounded = {entry for entry in base if "==" not in entry}
    assert bounded == {"pydantic>=2.12.5,<3", "tigrbl-core>=0.4.12,<=0.4.13"}
    assert summary["base_dependency_count"] == len(base)
    assert summary["base_exact_pinned_dependency_count"] == len(base) - len(bounded)
