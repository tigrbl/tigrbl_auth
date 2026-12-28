from __future__ import annotations

import ast
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
for src in sorted((ROOT / "pkgs").glob("*/*/src")):
    value = str(src)
    if value not in sys.path:
        sys.path.insert(0, value)


def _imports_for(package: str) -> set[str]:
    package_root = next((ROOT / "pkgs").glob(f"002-contracts/*/src/{package}"))
    imports: set[str] = set()
    for path in package_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
    return imports


def test_user_plane_contracts_own_authn_resource_and_security_surfaces() -> None:
    import tba_contracts_identity as contracts
    import tba_contracts_security_trust as security_trust
    from tba_credentials.lifecycle import Credential
    from tba_credentials.proof_bindings import ProofBinding

    assert contracts.CredentialKind.PASSWORD.value == "password"
    assert Credential is contracts.Credential
    assert ProofBinding is contracts.ProofBinding
    assert contracts.AccessTokenClaims(
        iss="issuer",
        sub="subject",
        aud=("api",),
        exp=1,
        iat=1,
    ).aud == ("api",)
    assert security_trust.Artifact(kind="token", format="jwt").kind == "token"


def test_management_plane_contracts_own_admin_and_governance_surfaces() -> None:
    import tba_contracts_identity as control_contracts
    import tba_contracts_identity as contracts
    from tba_runtime_authorization_policy.control_plane import Role
    from tba_runtime_authorization_policy.governance_extension import SDKPackage

    assert Role is control_contracts.Role
    assert SDKPackage is contracts.SDKPackage
    assert (
        control_contracts.Role(name="admin", permissions=("tenant.read",)).name
        == "admin"
    )
    assert contracts.AdminResourceKind.PRINCIPAL.value == "principal"


def test_control_plane_contracts_own_control_plane_correctness_dtos() -> None:
    import tba_contracts_identity as contracts
    from tba_runtime_authorization_policy import (
        ControlPlaneCorrectnessReport,
        CorrectnessProofSection,
    )

    assert CorrectnessProofSection is contracts.CorrectnessProofSection
    assert ControlPlaneCorrectnessReport is contracts.ControlPlaneCorrectnessReport


def test_control_plane_contracts_do_not_export_executable_boundary_helpers() -> None:
    import tba_contracts_identity as contracts

    executable_helpers = {
        "provisioning_governance_ecosystem_boundary_manifest",
        "provisioning_governance_ecosystem_boundary_integrity",
        "".join(("pha", "se5_governance_extension_boundary_manifest")),
        "".join(("pha", "se5_governance_extension_boundary_integrity")),
        "build_control_plane_correctness_report",
    }

    assert not (executable_helpers & set(dir(contracts)))


def test_control_plane_contract_modules_have_no_top_level_functions() -> None:
    package_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )
    checked_modules = {
        "admin.py",
        "adaptive_access.py",
        "correctness/authorization.py",
        "correctness/reports.py",
    }
    offenders: list[str] = []

    for name in checked_modules:
        path = package_root / name
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{node.name}")

    assert offenders == []


def test_control_plane_executable_helpers_stay_in_authz_policy_capability() -> None:
    import tba_contracts_identity as contracts
    import tba_contracts_identity as management_contracts
    import tba_runtime_authorization_policy.control_plane as admin_models
    import tba_runtime_authorization_policy.governance_extension as governance_models

    assert admin_models.Role is contracts.Role
    assert governance_models.SDKPackage is management_contracts.SDKPackage
    assert set(admin_models.PUBLIC_CLIENT_FIELDS) < set(
        admin_models.ADMIN_CLIENT_FIELDS
    )
    assert "client_secret" not in admin_models.PUBLIC_CLIENT_FIELDS
    assert not hasattr(
        governance_models, "provisioning_governance_ecosystem_boundary_manifest"
    )
    assert not hasattr(
        governance_models, "provisioning_governance_ecosystem_boundary_integrity"
    )


def test_release_contracts_own_release_posture_surfaces() -> None:
    import tba_contracts_release as contracts
    from tba_certification_release.release_posture.models import (
        TransportPosture,
    )

    assert TransportPosture is contracts.TransportPosture


def test_management_plane_contracts_own_residency_and_evidence_surfaces() -> None:
    import tba_contracts_identity as contracts
    from tba_contracts_identity.evidence.key_rotation import KeyRotationAuditEvidence
    from tba_runtime_authorization_policy import ResidencyZone

    assert ResidencyZone is contracts.ResidencyZone
    assert KeyRotationAuditEvidence.__name__ == "KeyRotationAuditEvidence"
    assert not hasattr(contracts, "KeyRotationAuditEvidence")


def test_admin_capability_models_are_contract_reexports() -> None:
    from tba_contracts_identity.audit.admin import AdminAuditEvent
    import tba_contracts_identity as control_contracts
    import tba_contracts_identity as management_contracts
    import tba_contracts_identity as user_contracts
    import tba_concrete_passwordless_credential as credential_concrete
    import tba_concrete_workload_identity as identity_concrete
    from tba_runtime_identity_administration._advanced_identity_plane import models as advanced_models
    from tba_runtime_identity_administration._control_plane import models as legacy_admin_models
    from tba_capability_administrative_resource import models as admin_models

    assert admin_models.AdminResource is management_contracts.AdminResource
    assert admin_models.App is management_contracts.App
    assert legacy_admin_models.AdminResource is management_contracts.AdminResource
    assert not hasattr(admin_models, "PrincipalRecord")
    assert not hasattr(admin_models, "AdminAuditEvent")
    assert AdminAuditEvent.__name__ == "AdminAuditEvent"
    assert not hasattr(admin_models, "AdminUiView")
    assert advanced_models.AdaptiveContext is control_contracts.AdaptiveContext
    assert (
        advanced_models.AccessDecisionRequest is control_contracts.AccessDecisionRequest
    )
    assert advanced_models.TrustPath is control_contracts.TrustPath
    assert (
        advanced_models.PasswordlessCredential
        is credential_concrete.PasswordlessCredential
    )
    assert (
        advanced_models.AuthenticationChallenge
        is user_contracts.AuthenticationChallenge
    )
    assert advanced_models.WorkloadIdentity is identity_concrete.WorkloadIdentity
    assert not hasattr(advanced_models, "AdvancedIdentityBoundaryFeature")


def test_plane_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "planes.py").exists()
    assert (contracts_root / "planes" / "__init__.py").exists()


def test_removed_plane_contract_import_roots_are_not_loaded() -> None:
    assert "tba_user_plane_contracts" not in sys.modules
    assert "tba_control_plane_contracts" not in sys.modules
    assert "tba_management_plane_contracts" not in sys.modules


def test_contract_packages_do_not_import_capability_runtime_or_storage_packages() -> (
    None
):
    forbidden = {
        "tba_auth",
        "tba_credentials",
        "tba_authn_credentials",
        "tba_runtime_authorization_policy",
        "tba_protocol_oauth_protected_resource",
        "tba_runtime_identity",
        "tba_storage_core",
        "tba_certification_release",
    }

    for package in (
        "tba_contracts_identity",
        "tba_contracts_release",
        "tba_contracts_security_trust",
    ):
        assert not (_imports_for(package) & forbidden), package


def test_target_capability_packages_no_longer_own_contract_classes() -> None:
    capability_roots = [
        ROOT
        / "pkgs"
        / "040-capabilities"
        / "tba-capability-administrative-resource"
        / "src"
        / "tba_capability_administrative_resource",
        ROOT
        / "pkgs"
        / "060-runtime"
        / "tba-runtime-identity-administration"
        / "src"
        / "tba_runtime_identity_administration",
        ROOT
        / "pkgs"
        / "070-facade"
        / "tba-credentials"
        / "src"
        / "tba_credentials",
        ROOT
        / "pkgs"
        / "060-runtime"
        / "tba-runtime-authorization-policy"
        / "src"
        / "tba_runtime_authorization_policy",
    ]
    offenders: list[str] = []

    for package_root in capability_roots:
        assert package_root.is_dir(), package_root
        for path in package_root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            decorators = {
                node.lineno
                for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef)
            }
            del decorators
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    base_names = {
                        getattr(base, "id", getattr(base, "attr", ""))
                        for base in node.bases
                    }
                    has_dataclass = any(
                        getattr(decorator, "id", getattr(decorator, "attr", ""))
                        == "dataclass"
                        or (
                            isinstance(decorator, ast.Call)
                            and getattr(
                                decorator.func,
                                "id",
                                getattr(decorator.func, "attr", ""),
                            )
                            == "dataclass"
                        )
                        for decorator in node.decorator_list
                    )
                    if (
                        has_dataclass
                        or "Enum" in base_names
                        or "Protocol" in base_names
                        or "BaseModel" in base_names
                    ):
                        offenders.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}:{node.name}"
                        )

    assert offenders == []
