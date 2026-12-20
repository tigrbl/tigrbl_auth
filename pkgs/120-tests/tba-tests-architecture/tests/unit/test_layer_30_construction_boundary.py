from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
RUNTIME_SRC = (
    ROOT
    / "pkgs"
    / "030-storage-runtime"
    / "tba-runtime-identity-storage"
    / "src"
    / "tba_runtime_identity_storage"
)


def test_new_table_runtime_construction_surface_has_no_higher_layer_imports() -> None:
    files = (
        RUNTIME_SRC / "initialize.py",
        RUNTIME_SRC / "tables/__init__.py",
        RUNTIME_SRC / "inventory.py",
        *(ROOT / "pkgs/030-storage-runtime").glob(
            "tba-durability-*/src/*/specifications/*.py"
        ),
    )
    forbidden_prefixes = (
        "tba_protocol_",
        "tba_runtime_identity.",
        "tba_server_identity",
        "tba_router_",
    )

    for file in files:
        tree = ast.parse(file.read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        assert not any(
            module == "tba_runtime_identity" or module.startswith(forbidden_prefixes)
            for module in imports
        ), file


def test_layer_30_has_no_http_or_protocol_provider_ownership() -> None:
    forbidden_prefixes = (
        "tba_router_",
        "tba_protocol_",
        "tba_authenticator_",
        "tba_protocol_oauth_protected_resource",
        "tba_provider_identity_jose",
        "tba_runtime_identity.",
        "tba_server_identity",
        "tba_secret_hashing_",
    )
    forbidden_tba_symbols = {"Request", "TigrblApp"}

    for file in RUNTIME_SRC.rglob("*.py"):
        if file.name == "engine.py":
            # Time-bounded compatibility facade; engine construction is layer 60.
            continue
        tree = ast.parse(file.read_text(encoding="utf-8"))
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
                if node.module == "tigrbl":
                    assert not (
                        forbidden_tba_symbols & {alias.name for alias in node.names}
                    ), file
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr != "route", file

        assert not any(
            module == "tba_runtime_identity" or module.startswith(forbidden_prefixes)
            for module in imports
        ), file
        assert "HTTPException" not in {
            node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
        }, file


def test_layer_30_has_no_repository_or_store_abstraction_modules() -> None:
    forbidden_suffixes = ("Repository", "Store", "UnitOfWork")
    for file in RUNTIME_SRC.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        class_names = {
            node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
        }
        assert not any(name.endswith(forbidden_suffixes) for name in class_names), file

    for removed in (
        "repositories.py",
        "credential_repositories.py",
        "presentation_repositories.py",
        "attestation_repositories.py",
        "security_event_repositories.py",
        "workload_repositories.py",
        "replay_repository.py",
    ):
        assert not (RUNTIME_SRC / removed).exists()


def _owned_table(name):
    # Inspect the unique physical owner. Core modules only implement lazy re-exports.
    (owner,) = [
        path
        for path in (ROOT / "pkgs/001-storage").glob(
            f"tba-storage-*/src/*/tables/{name}/_table.py"
        )
        if "tba-storage-core" not in path.parts
    ]
    assert "class " in owner.read_text(encoding="utf-8")
    return owner


def test_authorization_mutations_are_not_defined_by_layer_01_tables() -> None:
    for name in ("tenant_membership", "delegated_admin_scope", "attribute_policy"):
        _assert_data_only(name)


def _assert_data_only(name):
    source = _owned_table(name).read_text(encoding="utf-8")
    assert "op_ctx" not in source
    assert not any(
        isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef))
        for node in ast.walk(ast.parse(source))
    )


def test_oidc_replay_mutation_is_not_defined_by_layer_01_table() -> None:
    _assert_data_only("backchannel_logout_replay")


def test_oauth_state_mutations_are_not_defined_by_layer_01_tables() -> None:
    for name in ("auth_code", "client_registration", "revoked_token"):
        _assert_data_only(name)


def test_session_consent_logout_mutations_are_not_layer_01_operations() -> None:
    for name in ("auth_session", "consent", "logout_state"):
        assert "op_ctx" not in _owned_table(name).read_text(encoding="utf-8")


def test_token_record_lifecycle_is_not_defined_by_layer_01() -> None:
    table = _owned_table("token_record")
    assert not (table.parent / "_operations.py").exists()
    assert "op_ctx" not in table.read_text(encoding="utf-8")
