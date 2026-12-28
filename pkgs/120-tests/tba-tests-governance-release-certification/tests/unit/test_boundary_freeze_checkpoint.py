from __future__ import annotations

from pathlib import Path

import yaml

from tba_auth.cli.boundary import validate_scope_freeze_metadata

ROOT = Path(__file__).resolve().parents[5]


def test_boundary_freeze_metadata_matches_retained_scope() -> None:
    scope = yaml.safe_load(
        (ROOT / "compliance/targets/certification_scope.yaml").read_text(
            encoding="utf-8"
        )
    )
    failures, summary = validate_scope_freeze_metadata(scope)
    assert failures == []
    assert summary["scope_freeze_present"] is True
    assert summary["scope_freeze_retained_target_count"] == 48
    assert summary["scope_freeze_retained_rfc_target_count"] == 30
    assert summary["scope_freeze_retained_non_rfc_target_count"] == 18
    assert summary["scope_freeze_deferred_target_count"] == 27
    assert summary["scope_freeze_retained_target_identity_hash_matches"] is True


def test_boundary_freeze_lists_required_prohibited_expansions() -> None:
    scope = yaml.safe_load(
        (ROOT / "compliance/targets/certification_scope.yaml").read_text(
            encoding="utf-8"
        )
    )
    freeze = scope["boundary_freeze"]
    prohibited = set(freeze["prohibited_expansions"])
    assert {
        "RFC 7800",
        "RFC 8417",
        "RFC 8291",
        "RFC 8812",
        "RFC 8932",
        "OAuth 2.1 alignment profile",
        "SAML IdP/SP",
        "LDAP/AD federation",
        "SCIM",
        "policy-platform/federation breadth outside the declared boundary",
    } <= prohibited
    assert freeze["no_target_count_drift_during_closeout"] is True
    assert freeze["closeout_scope_expansion_requires_separate_program"] is True
    assert freeze["fully_featured_claim_boundary_fixed"] is True


def test_webpush_and_dns_privacy_are_opt_in_quarantined_extensions():
    from tba_runtime_identity.deployment import EXTENSION_REGISTRY, resolve_deployment

    scope = yaml.safe_load(
        (ROOT / "compliance/targets/certification_scope.yaml").read_text(
            encoding="utf-8"
        )
    )
    deferred = {target["label"]: target for target in scope["deferred_targets"]}
    for name, target, flag in (
        ("webpush", "RFC 8291", "enable_rfc8291"),
        ("dns-privacy", "RFC 8932", "enable_rfc8932"),
    ):
        assert deferred[target]["kind"] == "extension-quarantine"
        assert target in scope["boundary_freeze"]["prohibited_expansions"]
        assert EXTENSION_REGISTRY[name]["targets"] == (target,)
        assert EXTENSION_REGISTRY[name]["boundary"] == "extension_quarantine"
        baseline = resolve_deployment(profile="baseline")
        assert name not in baseline.extensions
        assert not baseline.flag_enabled(flag)
        enabled = resolve_deployment(profile="baseline", flag_overrides={flag: True})
        assert name in enabled.extensions
        assert enabled.flag_enabled(flag)


def test_fido_profile_requires_external_evidence_before_claiming_certification():
    from tba_profile_fido2_server import (
        CertificationEvidence,
        DEFAULT_REQUIREMENTS,
        certification_claimable,
    )

    assert DEFAULT_REQUIREMENTS.webauthn_revision == "level-2"
    assert DEFAULT_REQUIREMENTS.required_algorithms
    assert DEFAULT_REQUIREMENTS.attestation_formats
    assert not certification_claimable(None)
    assert not certification_claimable(CertificationEvidence("internal", "1", True))
