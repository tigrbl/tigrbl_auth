from __future__ import annotations

import ast
import importlib
import importlib.util
from pathlib import Path



def test_storage_does_not_export_provenance_builders() -> None:
    assert importlib.util.find_spec("tba_storage_core.provenance") is None


def test_storage_tables_do_not_export_ambient_session_module() -> None:
    assert importlib.util.find_spec("tba_storage_core.tables._session") is None

    runtime_session = importlib.import_module("tba_runtime_identity_storage.session")
    assert runtime_session.storage_session.__module__ == "tba_runtime_identity_storage.session"
    assert runtime_session.resolve_storage_provider.__module__ == "tba_runtime_identity_storage.session"


def test_storage_table_import_does_not_activate_tba_runtime_bindings() -> None:
    storage_tables_source = Path(
        "pkgs/001-storage/tba-storage-core/src/"
        "tba_storage_core/tables/__init__.py"
    ).read_text(encoding="utf-8")
    registry_source = Path(
        "pkgs/001-storage/tba-storage-core/src/"
        "tba_storage_core/tables/_registry.py"
    ).read_text(encoding="utf-8")

    assert "from tigrbl import bind" not in storage_tables_source
    assert "from tigrbl import bind" not in registry_source
    assert "bind(" not in storage_tables_source
    assert "rebind(" not in storage_tables_source

    runtime_initializer = importlib.import_module(
        "tba_runtime_identity_storage.initialize"
    )
    assert callable(runtime_initializer.initializeIdentityRuntimeTables)


TABLE_MODULE_EXPORTS = {
    "access_review_campaign": ("AccessReviewCampaign",),
    "access_review_decision": ("AccessReviewDecision",),
    "access_review_item": ("AccessReviewItem",),
    "attribute_policy": ("AttributePolicy",),
    "audit_event": ("AuditEvent",),
    "auth_code": ("AuthCode",),
    "auth_session": ("AuthSession",),
    "authentication_challenge": ("AuthenticationChallenge",),
    "authority_derivation_graph": (
        "AuthorityDerivationGraph",
        "AuthorityDerivationGraphNode",
        "AuthorityDerivationGraphEdge",
    ),
    "authorization_server": ("AuthorizationServer",),
    "client": ("Client", "_CLIENT_ID_RE"),
    "client_registration": ("ClientRegistration",),
    "consent": ("Consent",),
    "credential": ("Credential",),
    "credential_audit_event": ("CredentialAuditEvent",),
    "credential_api_key": ("CredentialApiKey",),
    "credential_client_secret": ("CredentialClientSecret",),
    "credential_dpop_key": ("CredentialDpopKey",),
    "credential_mfa_factor": ("CredentialMfaFactor",),
    "credential_mtls_certificate": ("CredentialMtlsCertificate",),
    "credential_password": ("CredentialPassword",),
    "credential_recovery_code": ("CredentialRecoveryCode",),
    "credential_service_key": ("CredentialServiceKey",),
    "credential_webauthn_passkey": ("CredentialWebAuthnPasskey",),
    "device_code": ("DeviceCode",),
    "dpop_nonce": ("DpopNonce",),
    "dpop_replay": ("DpopReplay",),
    "delegated_admin_scope": ("DelegatedAdminScope",),
    "delegation_grant": (
        "DelegationGrant",
        "DelegationGrantRecord",
        "DelegationGrantScope",
        "DelegationGrantProof",
        "DelegationGrantEdge",
        "DelegationGrantTokenLink",
    ),
    "entitlement": ("Entitlement",),
    "entitlement_assignment": ("EntitlementAssignment",),
    "crypto_key": ("CryptoKey",),
    "crypto_key_version": ("CryptoKeyVersion",),
    "key_rotation_event": ("KeyRotationEvent",),
    "key_rotation_policy": ("KeyRotationPolicy",),
    "key_envelope": ("KeyEnvelope",),
    "key_attestation_evidence": ("KeyAttestationEvidence",),
    "logout_state": ("LogoutState",),
    "machine_identity": ("MachineIdentity",),
    "policy": ("Policy",),
    "principal": ("Principal",),
    "principal_key_binding": ("PrincipalKeyBinding",),
    "policy_set": ("PolicySet",),
    "policy_set_member": ("PolicySetMember",),
    "policy_target": ("PolicyTarget",),
    "policy_version": ("PolicyVersion",),
    "pushed_authorization_request": (
        "PushedAuthorizationRequest",
        "DEFAULT_PAR_EXPIRY",
    ),
    "realm": ("Realm",),
    "revoked_token": ("RevokedToken",),
    "residency_zone": ("ResidencyZone",),
    "role": ("Role",),
    "service_identity": ("ServiceIdentity",),
    "subject_alias": ("SubjectAlias",),
    "tenant": ("Tenant",),
    "tenant_membership": ("TenantMembership",),
    "tenant_residency": ("TenantResidency",),
    "token_record": ("TokenRecord",),
    "trust_federation_graph": (
        "TrustFederationGraph",
        "TrustFederationGraphNode",
        "TrustFederationGraphEdge",
    ),
    "user": ("User",),
    "workload_identity": ("WorkloadIdentity",),
}


def test_tba_auth_tables_reexport_canonical_storage_symbols() -> None:
    auth_tables = importlib.import_module("tba_auth.tables")
    storage_tables = importlib.import_module("tba_storage_core.tables")

    for name in storage_tables.__all__:
        assert getattr(auth_tables, name) is getattr(storage_tables, name)

    for module_name, exports in TABLE_MODULE_EXPORTS.items():
        auth_module = importlib.import_module(f"tba_auth.tables.{module_name}")
        storage_module = importlib.import_module(
            f"tba_storage_core.tables.{module_name}"
        )
        for exported in exports:
            assert getattr(auth_module, exported) is getattr(storage_module, exported)


def test_renamed_identity_credential_tables_do_not_keep_legacy_modules() -> None:
    storage_tables = importlib.import_module("tba_storage_core.tables")

    for legacy_name in ("ApiKey", "Service", "ServiceKey"):
        assert legacy_name not in storage_tables.__all__
        assert not hasattr(storage_tables, legacy_name)

    for module_name in ("api_key", "service", "service_key"):
        assert importlib.util.find_spec(f"tba_storage_core.tables.{module_name}") is None
        assert importlib.util.find_spec(f"tba_auth.tables.{module_name}") is None


def test_renamed_crypto_key_tables_do_not_keep_legacy_modules() -> None:
    storage_tables = importlib.import_module("tba_storage_core.tables")

    for legacy_name in ("Key", "KeyVersion"):
        assert legacy_name not in storage_tables.__all__
        assert not hasattr(storage_tables, legacy_name)

    for module_name in ("key", "key_version"):
        assert importlib.util.find_spec(f"tba_storage_core.tables.{module_name}") is None
        assert importlib.util.find_spec(f"tba_auth.tables.{module_name}") is None


def test_tba_auth_tables_and_db_facades_reexport_storage_symbols() -> None:
    auth_tables = importlib.import_module("tba_auth.tables")
    storage_tables = importlib.import_module("tba_storage_core.tables")
    auth_db = importlib.import_module("tba_auth.db")
    runtime_db = importlib.import_module("tba_runtime_identity_storage.engine")

    for name in storage_tables.__all__:
        assert getattr(auth_tables, name) is getattr(storage_tables, name)

    assert auth_db.ENGINE is runtime_db.ENGINE
    assert auth_db.dsn == runtime_db.dsn
    assert auth_db.get_db is runtime_db.get_db

    auth_realm = importlib.import_module("tba_auth.tables.realm")
    storage_realm = importlib.import_module("tba_storage_core.tables.realm")
    assert auth_realm.Realm is storage_realm.Realm


def test_orm_export_paths_are_not_supported() -> None:
    assert importlib.util.find_spec("tba_auth.orm") is None
    assert importlib.util.find_spec("tba_storage_core.orm") is None


def test_tba_auth_persistence_facade_reexports_storage_helpers() -> None:
    auth_persistence = importlib.import_module("tba_auth.services.persistence")
    runtime_persistence = importlib.import_module(
        "tba_runtime_identity_storage.persistence"
    )

    for name in runtime_persistence.__all__:
        assert getattr(auth_persistence, name) is getattr(runtime_persistence, name)

    assert importlib.util.find_spec("tba_storage_core.persistence") is None


def test_runtime_owns_consent_and_registration_lifecycle_adapters() -> None:
    runtime = importlib.import_module("tba_runtime_identity_storage")

    assert callable(runtime.record_consent_async)
    assert callable(runtime.revoke_consent_async)
    assert callable(runtime.get_client_registration_async)
    assert callable(runtime.upsert_client_registration_async)


def test_tba_auth_migration_facades_reexport_storage_helpers() -> None:
    auth_migrations = importlib.import_module("tba_auth.migrations")
    auth_runtime = importlib.import_module("tba_auth.migrations.runtime")
    auth_helpers = importlib.import_module("tba_auth.migrations.helpers")
    storage_migrations = importlib.import_module("tba_storage_core.migrations")
    storage_runtime = importlib.import_module("tba_runtime_identity_storage.migrations.runtime")
    storage_runtime_migrations = importlib.import_module("tba_runtime_identity_storage.migrations")
    storage_helpers = importlib.import_module("tba_storage_core.migrations.helpers")

    for name in storage_migrations.__all__:
        assert getattr(auth_migrations, name) is getattr(storage_migrations, name)
    for name in storage_runtime_migrations.__all__:
        assert getattr(auth_migrations, name) is getattr(storage_runtime_migrations, name)
    for name in storage_runtime.__all__:
        assert getattr(auth_runtime, name) is getattr(storage_runtime, name)
    for name in storage_helpers.__all__:
        assert getattr(auth_helpers, name) is getattr(storage_helpers, name)


def test_executable_migration_runtime_lives_above_storage() -> None:
    assert importlib.util.find_spec("tba_storage_core.migrations.runtime") is None

    runtime = importlib.import_module("tba_runtime_identity_storage.migrations.runtime")
    assert runtime.VERSIONS_DIR.name == "versions"
    from importlib.resources import files

    assert runtime.VERSIONS_DIR == files("tba_storage_core").joinpath("migrations", "versions")
    assert "tba_storage_core" in runtime.VERSIONS_DIR.parts


def test_operator_service_composition_lives_above_storage() -> None:
    old_modules = (
        "tba_storage_core.operator_store",
        "tba_storage_core.resource_service",
        "tba_storage_core.session_service",
        "tba_storage_core.audit",
        "tba_storage_core.portability",
        "tba_storage_core._operator_store",
        "tba_storage_core._resource_service",
    )
    for module_name in old_modules:
        assert importlib.util.find_spec(module_name) is None

    runtime_modules = (
        "tba_runtime_identity_storage.operator_store",
        "tba_runtime_identity_storage.resource_service",
        "tba_runtime_identity_storage.session_service",
        "tba_runtime_identity_storage.audit",
        "tba_runtime_identity_storage.portability",
        "tba_runtime_identity_storage._operator_store",
        "tba_runtime_identity_storage._resource_service",
        "tba_runtime_identity_storage.key_management",
    )
    for module_name in runtime_modules:
        assert importlib.import_module(module_name).__name__ == module_name


def test_lower_layers_do_not_import_storage_runtime_composition() -> None:
    lower_layers = (
        Path("pkgs/000-primitives"),
        Path("pkgs/001-storage"),
        Path("pkgs/002-contracts"),
        Path("pkgs/005-bases"),
        Path("pkgs/010-concrete"),
        Path("pkgs/020-providers"),
    )
    offenders: list[str] = []
    for root in lower_layers:
        for path in root.rglob("*.py"):
            if "tba_runtime_identity_storage" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())

    assert offenders == []


def test_token_table_route_does_not_call_sync_session_observer() -> None:
    path = Path(
        "pkgs/001-storage/tba-storage-core/src/"
        "tba_storage_core/tables/token_record/_table.py"
    )
    source = path.read_text(encoding="utf-8")

    assert "observe_token_response" not in source
    assert "session_service" not in source


def test_tba_auth_table_modules_do_not_define_duplicate_table_classes() -> None:
    table_dir = Path("pkgs/070-facade/tba-auth/src/tba_auth/tables")
    for path in table_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        class_defs = [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        assert class_defs == [], f"{path} defines duplicate table classes: {class_defs}"


def test_tba_auth_migration_modules_do_not_define_duplicate_runtime_logic() -> None:
    migration_files = [
        Path("pkgs/070-facade/tba-auth/src/tba_auth/migrations/__init__.py"),
    ]
    for path in migration_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        class_defs = [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        function_defs = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        assert class_defs == [], f"{path} defines duplicate migration classes: {class_defs}"
        assert function_defs == [], f"{path} defines duplicate migration functions: {function_defs}"


def test_storage_package_does_not_import_compat_table_facades() -> None:
    storage_root = Path("pkgs/001-storage/tba-storage-core/src/tba_storage_core")
    offenders = []
    for path in storage_root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "from tba_auth.tables" in text or "import tba_auth.tables" in text:
            offenders.append(str(path))
    assert offenders == []


def test_storage_migrations_import_canonical_models() -> None:
    migration_root = Path(
        "pkgs/001-storage/tba-storage-core/src/tba_storage_core/migrations"
    )
    migration_files = list(migration_root.rglob("*.py"))
    assert migration_files
    for path in migration_files:
        text = path.read_text(encoding="utf-8")
        assert "tba_auth.tables" not in text
