"""Add workspace lifecycle state to the canonical tenant table."""

from sqlalchemy import inspect
from tigrbl_migrations import Migration


def _tenant_table(connection):
    schema = "authn" if "authn" in inspect(connection).get_schema_names() else None
    return schema, "authn.tenants" if schema == "authn" else "tenants"


def upgrade(connection):
    schema, table = _tenant_table(connection)
    columns = inspect(connection).get_columns("tenants", schema=schema)
    if not any(column["name"] == "is_active" for column in columns):
        connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE")


def downgrade(connection):
    schema, table = _tenant_table(connection)
    columns = inspect(connection).get_columns("tenants", schema=schema)
    if any(column["name"] == "is_active" for column in columns):
        connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN is_active")


MIGRATION = Migration(
    component="tigrbl.identity.storage.tenancy",
    revision="8aa5aeda-7744-499b-923e-eb31104fda84",
    parents=("69854e73-52d3-53ec-9542-6737159e42d6",),
    kind="standard",
    reversible=True,
    upgrade=upgrade,
    downgrade=downgrade,
)
