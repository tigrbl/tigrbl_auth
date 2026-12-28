"""Boundary checks for provider umbrella compatibility migrations."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[5]


def test_provider_taxonomy_names_canonical_destinations() -> None:
    taxonomy = yaml.safe_load(
        (ROOT / "architecture" / "provider-package-taxonomy.yaml").read_text(
            encoding="utf-8"
        )
    )
    migrations = taxonomy["retired_packages"]

    assert migrations["tigrbl-authn-credentials"] == {
        "target": "tba-credentials",
        "target_layer": "070-facade",
    }
    assert migrations["tba-provider-security-cose"]["target"] == (
        "tba-concrete-cose-plus-tba-provider-cose-cryptography"
    )


def test_compatibility_packages_reexport_canonical_objects(archived_module) -> None:
    from tba_router_administration_gate import AdminGate
    from tba_concrete_cose import decode_cose_key
    from tba_credentials.lifecycle import hash_secret

    with pytest.warns(DeprecationWarning):
        admin = archived_module(
            "tigrbl_authz_policy_admin_gate",
            {"tigrbl_auth_router_admin_gate": "tba_router_administration_gate"},
        )
    with pytest.warns(DeprecationWarning):
        cose = archived_module("tba_provider_security_cose")

    assert admin.AdminGate is AdminGate
    assert cose.decode_cose_key is decode_cose_key
    for legacy in ("tigrbl_authn_credentials", "tigrbl_principal_authentication"):
        lifecycle = archived_module(
            f"{legacy}.lifecycle", {"tigrbl_credentials.lifecycle": "tba_credentials.lifecycle"}
        )
        assert lifecycle.hash_secret is hash_secret


def test_credentials_facade_covers_each_credential_domain() -> None:
    import tba_credentials as credentials

    assert credentials.CredentialKind.PASSWORD.value == "password"
    assert credentials.digital.DigitalCredential is not None
    assert credentials.workload.WorkloadCredential is not None


def test_new_layer20_packages_do_not_import_downstream_layers() -> None:
    roots = (
        ROOT / "pkgs" / "020-providers" / "tba-provider-cose-cryptography",
        ROOT / "pkgs" / "020-providers" / "tba-provider-jose-cryptography",
    )
    forbidden = (
        "tba_storage_core",
        "tba_runtime_identity_storage",
        "tba_runtime_identity",
        "tba_server_identity",
        "tba_protocol_",
        "tba_router_",
    )
    for root in roots:
        assert (root / "pyproject.toml").exists()
        source = "\n".join(
            path.read_text(encoding="utf-8") for path in root.rglob("*.py")
        )
        assert not any(name in source for name in forbidden), root.name


def test_extracted_capability_families_bind_reportable_operations(archived_module) -> None:
    import asyncio

    from tba_capability_access_governance import AccessGovernanceCapability
    from tba_capability_adaptive_authentication import AdaptiveAuthenticationCapability
    from tba_capability_key_administration import KeyAdministrationCapability
    from tba_capability_policy_administration import (
        PolicyAdministrationCapability,
    )
    from tba_capability_policy_assurance import PolicyAssuranceCapability

    advanced = archived_module(
        "tigrbl_advanced_authentication_capability.capability",
        {
            "tigrbl_capability": "tba_concrete_capability",
            "tigrbl_identity_contracts.capabilities": "tba_contracts_identity.capabilities",
        },
    )
    capabilities = (
        (advanced.AdvancedAuthenticationCapability(lambda value: value), "begin"),
        (AccessGovernanceCapability(lambda value: value), "manage_entitlements"),
        (AdaptiveAuthenticationCapability(lambda value: value), "evaluate_adaptive_context"),
        (KeyAdministrationCapability(lambda value: value), "rotate"),
        (PolicyAdministrationCapability(lambda value: value), "administer"),
        (PolicyAssuranceCapability(lambda value: value), "evaluate"),
    )
    for capability, operation in capabilities:
        assert asyncio.run(capability.call(operation, "ok")).value == "ok"
        assert operation in capability.capability_report()["bound_operations"]
