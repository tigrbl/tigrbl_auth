"""Adopt the frozen monolithic schema into component-owned migration ledgers."""

from __future__ import annotations

import importlib
import importlib.metadata
from dataclasses import replace

from sqlalchemy import inspect, text

from tba_storage_core.components import load_full_composition
from tigrbl_concrete.engine.sql_ledger import SQLMigrationLedger
from tigrbl_migrations import StorageComposition

revision = "0038_adopt_component_ownership"
down_revision = "0039_normalized_platform_iam"
branch_labels = None
depends_on = None

_COMPONENTS_AFTER_ADOPTION = frozenset({
    "tigrbl.identity.storage.agent-identity",
    "tigrbl.identity.storage.platform-administrator",
    "tigrbl.identity.storage.principal-directory",
})
_TENANCY_ADOPTION_REVISION = "69854e73-52d3-53ec-9542-6737159e42d6"


def _verify_owned_tables(conn, composition) -> None:
    inspector = inspect(conn)
    for manifest in composition.manifests:
        for owned in manifest.objects:
            if owned.kind != "table" or owned.model is None:
                continue
            if "." in owned.physical_name:
                schema, table_name = owned.physical_name.split(".", 1)
            else:
                schema, table_name = None, owned.physical_name
            if table_name not in set(inspector.get_table_names(schema=schema)):
                raise RuntimeError(f"cannot adopt missing table {owned.physical_name}")
            module_name, attribute = owned.model.split(":", 1)
            model = getattr(importlib.import_module(module_name), attribute)
            expected = {column.name for column in model.__table__.columns}
            actual = {column["name"] for column in inspector.get_columns(table_name, schema=schema)}
            if owned.physical_name == "authn.tenants" and "is_active" not in actual:
                expected.discard("is_active")
            if expected != actual:
                raise RuntimeError(
                    f"cannot adopt structurally different table {owned.physical_name}: "
                    f"expected columns {sorted(expected)}, found {sorted(actual)}"
                )


_IAM_HEAD = "5b573a6c-8268-5af3-a505-ea2c8a7c9dcc"
_IAM_INITIAL = "0ef0b038-e979-5ba7-b874-d36093292702"


def repair_adopted_iam_history(conn, migrations) -> None:
    """Complete the original head-only adoption without replaying IAM DDL."""
    ledger = SQLMigrationLedger(conn)
    applied = ledger.applied_revisions()
    if _IAM_HEAD not in applied or _IAM_INITIAL in applied:
        return
    by_revision = {migration.revision: migration for migration in migrations}
    head = by_revision[_IAM_HEAD]
    row = conn.execute(
        text(
            "SELECT artifact_version FROM tigrbl_schema_migrations "
            "WHERE component_id = :component AND revision = :revision "
            "AND application_mode = 'adopted' AND migration_checksum = :checksum"
        ),
        dict(component=head.component, revision=_IAM_HEAD, checksum=head.checksum()),
    ).one_or_none()
    if row is None:
        return  # Leave unexpected history to the orchestrator's integrity checks.
    execution_id = ledger.acquire_lock()
    try:
        ledger.record_migration(
            by_revision[_IAM_INITIAL],
            artifact_version=row[0],
            execution_id=execution_id,
            application_mode="adopted",
        )
    finally:
        ledger.release_lock(execution_id)


def upgrade(conn) -> None:
    composition, migrations = load_full_composition()
    historical = StorageComposition.from_manifests(*(
        manifest for manifest in composition.manifests
        if manifest.component_id not in _COMPONENTS_AFTER_ADOPTION
    ))
    _verify_owned_tables(conn, historical)
    by_revision = {migration.revision: migration for migration in migrations}
    ledger = SQLMigrationLedger(conn)
    ledger.bootstrap()
    execution_id = ledger.acquire_lock()
    try:
        for manifest in historical.manifests:
            artifact_version = importlib.metadata.version(manifest.distribution)
            if manifest.component_id == "tigrbl.identity.storage.authentication":
                # Adoption stamps the schema that the monolith actually created.
                # The orchestrator must still execute the credential data upgrade.
                manifest = replace(
                    manifest, migration_head="79c73e01-df92-5166-844d-b2e96bcae30b"
                )
            if manifest.component_id == "tigrbl.identity.storage.tenancy":
                manifest = replace(manifest, migration_head=_TENANCY_ADOPTION_REVISION)
            migration = by_revision[manifest.migration_head]
            # Legacy 0039 already installed both the initial schema and IAM tables.
            if migration.revision == _IAM_HEAD:
                ledger.record_migration(
                    by_revision[_IAM_INITIAL],
                    artifact_version=artifact_version,
                    execution_id=execution_id,
                    application_mode="adopted",
                )
            ledger.record_migration(
                migration,
                artifact_version=artifact_version,
                execution_id=execution_id,
                application_mode="adopted",
            )
            ledger.claim_objects(manifest, revision=migration.revision)
            ledger.record_component(manifest, artifact_version=artifact_version)
    finally:
        ledger.release_lock(execution_id)


def downgrade(conn) -> None:
    raise RuntimeError("component ownership adoption is forward-only")
