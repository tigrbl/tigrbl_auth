from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[5]
CONTRACTS = ROOT / "pkgs" / "002-contracts" / "tba-contracts-security-trust"
BASES = ROOT / "pkgs" / "005-bases" / "tba-bases-security-trust-domain"


def _absolute_import_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _pin(layer: str, package: str) -> str:
    manifest = ROOT / "pkgs" / layer / package / "pyproject.toml"
    version = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]["version"]
    return f"{package}=={version}"


def test_security_trust_contracts_depend_only_on_primitives() -> None:
    metadata = tomllib.loads((CONTRACTS / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["project"]["dependencies"] == [_pin("000-primitives", "tba-primitives-identity")]
    for path in sorted((CONTRACTS / "src").rglob("*.py")):
        imports = _absolute_import_roots(path)
        assert imports <= {
            "__future__",
            "dataclasses",
            "datetime",
            "tba_primitives_identity",
            "enum",
            "typing",
            "tba_contracts_security_trust",
        }, path


def test_security_trust_domain_bases_depend_only_on_contracts_and_peer_bases() -> None:
    metadata = tomllib.loads((BASES / "pyproject.toml").read_text(encoding="utf-8"))

    dependencies = metadata["project"]["dependencies"]
    assert {
        _pin("005-bases", "tba-bases-certificate"),
        _pin("005-bases", "tba-bases-capability"),
        _pin("005-bases", "tba-bases-claim"),
        _pin("005-bases", "tba-bases-did"),
        _pin("005-bases", "tba-bases-encryption"),
        _pin("005-bases", "tba-bases-key"),
        _pin("005-bases", "tba-bases-identity"),
        _pin("005-bases", "tba-bases-proof-of-possession"),
        _pin("005-bases", "tba-bases-protected-artifact"),
        _pin("005-bases", "tba-bases-signing"),
        _pin("005-bases", "tba-bases-token-introspection"),
        _pin("005-bases", "tba-bases-trust"),
        _pin("005-bases", "tba-bases-workload-identity"),
        _pin("005-bases", "tba-bases-authentication-context"),
        _pin("002-contracts", "tba-contracts-identity"),
        _pin("002-contracts", "tba-contracts-security-trust"),
    } == set(dependencies)
    for path in sorted((BASES / "src").rglob("*.py")):
        imports = _absolute_import_roots(path)
        assert imports <= {
            "__future__",
            "abc",
            "typing",
            "tba_bases_capability",
            "tba_bases_claim",
            "tba_bases_identity",
            "tba_contracts_identity",
            "tba_bases_identity_model",
            "tba_bases_authentication_context",
            "tba_bases_certificate",
            "tba_bases_did",
            "tba_bases_encryption",
            "tba_bases_key",
            "tba_bases_proof_of_possession",
            "tba_bases_protected_artifact",
            "tba_bases_signing",
            "tba_bases_token_introspection",
            "tba_bases_trust",
            "tba_bases_workload_identity",
            "tba_contracts_security_trust",
            "tba_bases_security_trust_domain",
        }, path


def test_security_trust_contract_and_base_packages_export_expected_surfaces() -> None:
    contracts = importlib.import_module("tba_contracts_security_trust")
    bases = importlib.import_module("tba_bases_security_trust_domain")

    assert contracts.ICapabilityProvider.__name__ == "ICapabilityProvider"
    assert contracts.Artifact.__name__ == "Artifact"
    assert contracts.JWTPayload.__module__ == "tba_contracts_security_trust.types"
    assert contracts.ProofBinding("dpop", {"jkt": "thumb"}).method == "dpop"
    assert contracts.DPoPBinding(
        jwk_thumbprint="thumb",
        htm="get",
        htu="https://api.example.test",
        jti="jti",
    ).confirmation_claim == {"jkt": "thumb"}
    assert contracts.MTLSBinding(certificate_thumbprint="thumb").confirmation_claim == {"x5t#S256": "thumb"}
    assert not hasattr(contracts, "KeyProfile")
    assert contracts.KeyUsage.KEK.value == "kek"
    assert contracts.KeyUsage.DEK.value == "dek"
    assert contracts.KEY_USAGE_SPECS[contracts.KeyUsage.KEK].default_ops == (
        contracts.KeyOperation.WRAP_KEY,
        contracts.KeyOperation.UNWRAP_KEY,
    )
    assert contracts.resolve_key_allowed_operations(
        kind=contracts.KeyKind.SYMMETRIC,
        usages=(contracts.KeyUsage.KEK,),
        allowed_ops=(contracts.KeyOperation.WRAP_KEY,),
    ) == (contracts.KeyOperation.WRAP_KEY,)
    assert contracts.KeyOperation.ENCAPSULATE.value == "encapsulate"
    assert contracts.KeyOperation.DECAPSULATE.value == "decapsulate"
    assert contracts.EncapsulateRequest(public_key="pub").public_key == "pub"
    assert bases.SigningDomainBase.__name__ == "SigningDomainBase"
    assert bases.SigningProviderBase.__name__ == "SigningProviderBase"
    assert bases.KeyWrappingProviderBase.__name__ == "KeyWrappingProviderBase"
    assert bases.KeyEncapsulationProviderBase.__name__ == "KeyEncapsulationProviderBase"
    assert bases.KeyProviderDomainBase.__name__ == "KeyProviderDomainBase"


def test_key_usage_specs_default_narrow_and_reject_expanded_operations() -> None:
    contracts = importlib.import_module("tba_contracts_security_trust")

    assert contracts.resolve_key_allowed_operations(
        kind="symmetric",
        usages=("dek",),
        allowed_ops=None,
    ) == (contracts.KeyOperation.ENCRYPT, contracts.KeyOperation.DECRYPT)
    assert contracts.resolve_key_allowed_operations(
        kind="symmetric",
        usages=("dek",),
        allowed_ops=("encrypt",),
    ) == (contracts.KeyOperation.ENCRYPT,)

    with pytest.raises(ValueError):
        contracts.resolve_key_allowed_operations(
            kind="symmetric",
            usages=("dek",),
            allowed_ops=("encrypt", "sign"),
        )

    with pytest.raises(ValueError):
        contracts.resolve_key_allowed_operations(
            kind="asymmetric",
            usages=("dek",),
        )
