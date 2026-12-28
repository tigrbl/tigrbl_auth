from __future__ import annotations

import ast
from importlib import import_module
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[5]
TAXONOMY = ROOT / "architecture" / "contract-package-taxonomy.yaml"
CONTRACTS = ROOT / "pkgs" / "002-contracts"
# These families are owned by dedicated submodules of the identity contracts
# distribution. Its package root remains the compatibility export surface.
IDENTITY_OWNERS = {
    "PlatformAdministrator": "admin_tenants",
    "ScopeMatchRequest": "authorization_scopes",
    "AdminAuditEvent": "audit.admin",
    "DelegatedAdminScope": "delegation.admin",
    "AccessReviewItem": "governance.accessreview",
}


def test_active_contract_taxonomy_names_live_packages() -> None:
    document = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    assert document["version"] == 1
    assert document["layer"] == "002-contracts"

    active = {
        package
        for group, families in document["families"].items()
        if group != "pending_extraction"
        for package in families.values()
    }
    for package in active:
        assert (CONTRACTS / package / "pyproject.toml").is_file(), package


def test_compatibility_facades_preserve_canonical_object_identity() -> None:
    pairs = (
        ("tba_contracts_claim", "tba_contracts_identity.claims", "Claim"),
        ("tba_contracts_did", "tba_contracts_identity.did", "Did"),
        (
            "tba_contracts_digital_credential",
            "tba_contracts_identity.digital_credentials",
            "DigitalCredential",
        ),
        (
            "tba_contracts_public_key_authentication",
            "tba_contracts_identity.public_key_authentication",
            "PublicKeyCredentialSource",
        ),
        (
            "tba_contracts_replay",
            "tba_contracts_identity.replay.reservations",
            "ReplayReservationPort",
        ),
        (
            "tba_contracts_security_event",
            "tba_contracts_identity.security_events",
            "SecurityEvent",
        ),
        (
            "tba_contracts_workload_identity",
            "tba_contracts_identity.workloads",
            "Svid",
        ),
        (
            "tba_contracts_attestation",
            "tba_contracts_identity.attestation",
            "AttestationEvidence",
        ),
        *((f"tba_contracts_identity.{owner}", "tba_contracts_identity", name)
          for name, owner in IDENTITY_OWNERS.items()),
    )
    for canonical_module, compatibility_module, name in pairs:
        canonical = getattr(import_module(canonical_module), name)
        compatibility = getattr(import_module(compatibility_module), name)
        assert compatibility is canonical, (compatibility_module, name)


def test_extracted_compatibility_modules_define_no_classes() -> None:
    roots = (
        "claims",
        "did",
        "digital_credentials",
        "public_key_authentication",
        "security_events",
        "workloads",
    )
    identity = (
        CONTRACTS
        / "tba-contracts-identity"
        / "src"
        / "tba_contracts_identity"
    )
    for root in roots:
        for path in (identity / root).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            assert not any(isinstance(node, ast.ClassDef) for node in ast.walk(tree)), path


def test_canonical_contract_packages_do_not_import_compatibility_aggregate() -> None:
    packages = (
        "tba-contracts-attestation",
        "tba-contracts-claim",
        "tba-contracts-did",
        "tba-contracts-digital-credential",
        "tba-contracts-public-key-authentication",
        "tba-contracts-replay",
        "tba-contracts-security-event",
        "tba-contracts-workload-identity",
        "tba-contracts-authorization",
    )
    for package in packages:
        assert (CONTRACTS / package / "src").is_dir(), package
        for path in (CONTRACTS / package / "src").rglob("*.py"):
            assert "tba_contracts_identity" not in path.read_text(encoding="utf-8"), path


def test_identity_contract_shims_export_canonical_objects_for_migrated_families() -> None:
    identity_contracts = import_module("tba_contracts_identity")
    for symbol, owner in IDENTITY_OWNERS.items():
        canonical_package = f"tba_contracts_identity.{owner}"
        canonical = getattr(import_module(canonical_package), symbol)
        assert canonical.__module__ == canonical_package
        assert getattr(identity_contracts, symbol) is canonical
