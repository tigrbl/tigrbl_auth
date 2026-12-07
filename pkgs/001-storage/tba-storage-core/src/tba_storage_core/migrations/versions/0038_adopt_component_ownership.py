"""Adopt the frozen monolithic schema into component-owned migration ledgers."""

from __future__ import annotations

import importlib
import importlib.metadata
from dataclasses import replace

from sqlalchemy import inspect

from tba_storage_core.components import load_full_composition
from tigrbl_migrations import MigrationLedger, StorageComposition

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


def upgrade(conn) -> None:
    composition, migrations = load_full_composition()
    historical = StorageComposition.from_manifests(*(
        manifest for manifest in composition.manifests
        if manifest.component_id not in _COMPONENTS_AFTER_ADOPTION
    ))
    _verify_owned_tables(conn, historical)
    by_revision = {migration.revision: migration for migration in migrations}
    ledger = MigrationLedger(conn)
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
