from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
CONTRACTS_ROOT = (
    ROOT
    / "pkgs"
    / "002-contracts"
    / "tba-contracts-identity"
    / "src"
    / "tba_contracts_identity"
)
CONCRETE = ROOT / "pkgs" / "010-concrete"
IDENTITIES = {
    "administrator_identity": "AdminIdentity",
    "client_identity": "ClientIdentity",
    "device_identity": "DeviceIdentity",
    "machine_identity": "MachineIdentity",
    "service_identity": "ServiceIdentity",
    "user_identity": "UserIdentity",
    "workload_identity": "WorkloadIdentity",
}
CREDENTIALS = {
    "credential_api_key": "ApiKeyCredential",
    "credential_client_secret": "ClientSecretCredential",
    "credential_dpop_key": "DpopKeyCredential",
    "credential_mfa": "MfaCredential",
    "mfa_factor": "MfaFactor",
    "credential_mtls_certificate": "MtlsCertificateCredential",
    "credential_passkey": "PasskeyCredential",
    "credential_password": "PasswordCredential",
    "credential_password_reset": "PasswordResetCredential",
    "passwordless_credential": "PasswordlessCredential",
    "service_credential": "ServiceCredential",
    "credential_service_key": "ServiceKeyCredential",
    "webauthn_credential": "WebAuthnCredential",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_contracts_do_not_own_concrete_identity_or_credential_variants() -> None:
    import tba_contracts_identity as contracts

    concrete_names = {
        "ApiKeyCredential",
        "DeviceIdentity",
        "DpopKeyCredential",
        "MachineIdentity",
        "MfaFactor",
        "MtlsCertificateCredential",
        "PasswordlessCredential",
        "ServiceCredential",
        "ServiceIdentity",
        "WebAuthnCredential",
        "WorkloadIdentity",
    }

    assert not (concrete_names & set(dir(contracts)))
    assert not (CONTRACTS_ROOT / "credentials" / "services.py").exists()
    assert not (CONTRACTS_ROOT / "credentials" / "webauthn.py").exists()
    assert not (CONTRACTS_ROOT / "credentials" / "passwordless.py").exists()
    assert not (CONTRACTS_ROOT / "credentials" / "factors.py").exists()
    assert not (CONTRACTS_ROOT / "principals" / "services.py").exists()
    assert not (CONTRACTS_ROOT / "principals" / "workloads.py").exists()
    assert not (CONTRACTS_ROOT / "principals" / "devices.py").exists()


def test_concrete_variants_subclass_contract_dataclasses() -> None:
    from importlib import import_module

    import tba_contracts_identity as contracts

    for families, base in ((IDENTITIES, contracts.Identity), (CREDENTIALS, contracts.Credential)):
        for package, name in families.items():
            implementation = getattr(import_module(f"tba_concrete_{package}"), name)
            assert issubclass(implementation, base), name


def test_concrete_layer_only_imports_lower_contract_surfaces() -> None:
    import sys

    allowed = set(sys.stdlib_module_names) | {
        "tba_primitives_identity",
        "tba_contracts_identity",
        "tba_bases_identity",
        "tba_bases_authentication_credential",
    }
    for package in IDENTITIES | CREDENTIALS:
        source = CONCRETE / f"tba-concrete-{package.replace('_', '-')}" / "src"
        assert source.is_dir(), source
        refinements = {"tba_concrete_totp"} if package == "credential_mfa" else set()
        for path in source.rglob("*.py"):
            assert not (_imports(path) - allowed - refinements), path
