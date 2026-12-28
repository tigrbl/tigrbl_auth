from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
PKGS = ROOT / "pkgs"

ALLOWED_NON_CONTRACT_ENUMS = {
    "JoseKeyStatus",
    "JoseKeyUse",
    "MatrixCellStatus",
    "ReadinessStatus",
    "SurfacePlane",
}


# Wire statuses and runtime state machines are local to these packages.
# Require the exact owner so a copy elsewhere still fails this guard.
LOCAL_ENUM_OWNERS = {
    "tba_protocol_bimi/types.py": {"AssertionStatus"},
    "tba_protocol_dmarc/types.py": {"PolicyStatus"},
    "tba_profile_communications_identity_bimi/types.py": {
        "CheckOutcome", "CertificateOutcome", "MarkType",
    },
    "tba_runtime_hosted_authorization_continuation/contracts.py": {
        "ContinuationStatus", "ContinuationReason",
    },
    "tba_runtime_mfa_lifecycle/contracts.py": {"CeremonyKind", "LifecycleStatus"},
    "tba_runtime_oidc_provider_logout/contracts.py": {"LogoutStatus"},
}


def _enum_class_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        base_names = {
            base.id
            for base in node.bases
            if isinstance(base, ast.Name)
        } | {
            base.attr
            for base in node.bases
            if isinstance(base, ast.Attribute)
        }
        if "Enum" in base_names:
            names.add(node.name)
    return names


def test_reusable_enums_resolve_from_contract_packages() -> None:
    from tba_contracts_identity import (
        AdminResourceKind,
        AdminResourceStatus,
    )
    from tba_runtime_identity_administration._control_plane import models as legacy_admin_models
    from tba_capability_administrative_resource import models as admin_models
    from tba_provider_identity_jose import boundary, keys
    from tba_concrete_identity_principals import factories as principal_factories
    from tba_contracts_identity import (
        BrowserStoragePolicy,
        OAuthGrantStatus,
        OidcSessionStatus,
        PrincipalKind,
        PrincipalStatus,
        TokenType,
    )
    from tba_protocol_oauth import protocol as oauth_protocol
    from tba_protocol_oauth.standards._rfc8693 import runtime as token_exchange
    from tba_protocol_oidc import provider as oidc_provider
    from tba_protocol_oidc_relying_party import client as rp_client

    from tba_contracts_identity import communications
    from tba_capability_communications_identity import DomainCheck, DomainOutcome

    assert DomainOutcome is communications.DomainOutcome
    assert DomainCheck is communications.DomainCheck
    assert boundary.JoseKeyStatus is keys.JoseKeyStatus
    assert boundary.JoseKeyUse is keys.JoseKeyUse
    assert principal_factories.PrincipalKind is PrincipalKind
    assert principal_factories.PrincipalStatus is PrincipalStatus
    assert oauth_protocol.OAuthGrantStatus is OAuthGrantStatus
    assert token_exchange.TokenType is TokenType
    assert oidc_provider.OidcSessionStatus is OidcSessionStatus
    assert rp_client.BrowserStoragePolicy is BrowserStoragePolicy
    assert admin_models.AdminResourceKind is AdminResourceKind
    assert admin_models.AdminResourceStatus is AdminResourceStatus
    assert legacy_admin_models.AdminResourceKind is AdminResourceKind
    assert not hasattr(admin_models, "AdminUiState")


def test_reusable_enums_are_not_defined_outside_contract_packages() -> None:
    offenders: list[str] = []
    for path in PKGS.rglob("*.py"):
        relative = path.relative_to(PKGS)
        if relative.parts[0] in {"000-primitives", "002-contracts"}:
            continue
        for enum_name in sorted(_enum_class_names(path)):
            owner = "/".join(relative.parts[-2:])
            if enum_name in LOCAL_ENUM_OWNERS.get(owner, ()):
                continue
            if enum_name in ALLOWED_NON_CONTRACT_ENUMS:
                continue
            offenders.append(f"{relative.as_posix()}::{enum_name}")

    assert offenders == []
