from __future__ import annotations

import importlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
for src in sorted((ROOT / "pkgs").glob("*/*/src")):
    value = str(src)
    if value not in sys.path:
        sys.path.insert(0, value)


def test_advanced_identity_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "advanced_identity.py").exists()
    assert (contracts_root / "authentication" / "__init__.py").exists()
    assert (contracts_root / "authentication" / "challenges.py").exists()
    assert not (contracts_root / "credentials" / "passwordless.py").exists()
    assert not (contracts_root / "credentials" / "webauthn.py").exists()
    assert not (contracts_root / "credentials" / "factors.py").exists()
    assert (contracts_root / "federation" / "__init__.py").exists()
    assert (contracts_root / "federation" / "providers.py").exists()
    assert (contracts_root / "federation" / "sessions.py").exists()
    assert not (contracts_root / "principals" / "devices.py").exists()
    assert not (contracts_root / "principals" / "workloads.py").exists()
    concrete_root = (
        ROOT
        / "pkgs"
        / "990-deprecated-unpublished"
        / "tigrbl-identity-identities-concrete"
        / "src"
        / "tigrbl_identity_identities_concrete"
    )
    credential_root = (
        ROOT
        / "pkgs"
        / "990-deprecated-unpublished"
        / "tigrbl-identity-credentials-concrete"
        / "src"
        / "tigrbl_identity_credentials_concrete"
    )
    assert (credential_root / "__init__.py").exists()
    assert (concrete_root / "__init__.py").exists()


def test_application_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert (contracts_root / "applications" / "__init__.py").exists()
    assert (contracts_root / "applications" / "models.py").exists()


def test_authority_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "authority_graph.py").exists()
    assert not (contracts_root / "authz" / "authority_roles.py").exists()
    assert not (contracts_root / "authz" / "authority_semantics.py").exists()
    assert not (contracts_root / "trust_domains.py").exists()
    assert (contracts_root / "authority" / "__init__.py").exists()
    assert (contracts_root / "authority" / "graph.py").exists()
    assert (contracts_root / "authority" / "roles.py").exists()
    assert (contracts_root / "authority" / "semantics.py").exists()
    assert (contracts_root / "authority" / "trust_domains.py").exists()
    assert not hasattr(__import__("tba_contracts_identity.admin").admin, "Role")

    from tba_contracts_identity.authority import Role

    assert Role.__module__ == "tba_contracts_identity.authority.roles"


def test_correctness_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "correctness.py").exists()
    assert not (contracts_root / "authz" / "correctness.py").exists()
    assert not (contracts_root / "authz" / "correctness_report.py").exists()
    assert (contracts_root / "correctness" / "__init__.py").exists()
    assert (contracts_root / "correctness" / "authorization.py").exists()
    assert (contracts_root / "correctness" / "reports.py").exists()


def test_invariant_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "invariants.py").exists()
    assert (contracts_root / "invariants" / "__init__.py").exists()


def test_liveness_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "liveness.py").exists()
    assert (contracts_root / "liveness" / "__init__.py").exists()
    assert not (
        ROOT
        / "pkgs"
        / "000-primitives"
        / "tba-primitives-identity"
        / "src"
        / "tba_primitives_identity"
        / "liveness.py"
    ).exists()

    import tba_contracts_identity.liveness as liveness

    assert liveness.ConvergenceEvent.__module__ == "tba_contracts_identity.liveness"
    assert liveness.ConvergenceState.__module__ == "tba_contracts_identity.liveness"
    assert (
        liveness.LivenessConvergenceReport.__module__
        == "tba_contracts_identity.liveness"
    )
    sys.modules.pop("tba_primitives_identity.liveness", None)
    try:
        importlib.import_module("tba_primitives_identity.liveness")
    except ModuleNotFoundError:
        pass
    else:  # pragma: no cover - fail if core starts owning liveness records again.
        raise AssertionError("tba_primitives_identity.liveness should not exist")


def test_replay_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "replay.py").exists()
    assert (contracts_root / "replay" / "__init__.py").exists()


def test_governance_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "governance.py").exists()
    assert (contracts_root / "governance" / "__init__.py").exists()
    assert (contracts_root / "governance" / "plugin" / "__init__.py").exists()
    assert (contracts_root / "governance" / "scim" / "__init__.py").exists()
    assert (contracts_root / "governance" / "entitlement" / "__init__.py").exists()
    assert (contracts_root / "governance" / "accessreview" / "__init__.py").exists()


def test_service_identity_contracts_are_placed_with_owning_domains() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "service_identity.py").exists()
    assert not (contracts_root / "service_identity").exists()
    assert not (contracts_root / "principals" / "services.py").exists()
    assert not (contracts_root / "credentials" / "services.py").exists()
    assert (contracts_root / "authentication" / "services.py").exists()
    assert (contracts_root / "delegation" / "admin.py").exists()


def test_delegation_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "delegation_lifecycle_models.py").exists()
    assert not (contracts_root / "authz" / "delegation_proofs.py").exists()
    assert (contracts_root / "delegation" / "__init__.py").exists()
    assert (contracts_root / "delegation" / "lifecycle.py").exists()
    assert (contracts_root / "delegation" / "proofs.py").exists()


def test_residency_contracts_are_domain_packaged() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "residency.py").exists()
    assert not (contracts_root / "authz" / "residency.py").exists()
    assert (contracts_root / "residency" / "__init__.py").exists()
    assert (contracts_root / "residency" / "errors.py").exists()
    assert (contracts_root / "residency" / "zones.py").exists()
    assert (contracts_root / "residency" / "records.py").exists()
    assert (contracts_root / "residency" / "decisions.py").exists()


def test_policy_contracts_are_domain_packaged_without_old_owners() -> None:
    contracts_root = (
        ROOT
        / "pkgs"
        / "002-contracts"
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )

    assert not (contracts_root / "authz" / "decisions.py").exists()
    assert not (contracts_root / "authz").exists()
    assert not (contracts_root / "key_rotation.py").exists()
    assert (contracts_root / "policy" / "__init__.py").exists()
    assert (contracts_root / "policy" / "conditions.py").exists()
    assert (contracts_root / "policy" / "decisions.py").exists()
    assert (contracts_root / "policy" / "definitions.py").exists()
    assert (contracts_root / "policy" / "effects.py").exists()
    assert (contracts_root / "policy" / "kinds.py").exists()
    assert (contracts_root / "policy" / "ports.py").exists()
    assert (contracts_root / "policy" / "requests.py").exists()
    assert (contracts_root / "policy" / "rules.py").exists()
    assert (contracts_root / "policy" / "versions.py").exists()
    assert (
        ROOT
        / "pkgs"
        / "010-concrete"
        / "tba-concrete-authorization-policy-rules"
        / "src"
        / "tba_concrete_authorization_policy_rules"
        / "__init__.py"
    ).exists()
