"""Initial owned schema."""

import tba_storage_tenancy.tables  # noqa: F401
import tba_storage_principals.tables  # noqa: F401
import tba_storage_workload_identity.tables  # noqa: F401
from tba_storage_agent_identity.tables import TABLE_MODELS
from tigrbl_migrations import Migration


def upgrade(connection):
    for model in TABLE_MODELS:
        model.__table__.create(bind=connection, checkfirst=True)


def downgrade(connection):
    for model in reversed(TABLE_MODELS):
        model.__table__.drop(bind=connection, checkfirst=True)


MIGRATION = Migration(
    component="tigrbl.identity.storage.agent-identity",
    revision="8aa5aeda-7744-499b-923e-eb31104fda83",
    parents=(),
    kind="standard",
    reversible=True,
    upgrade=upgrade,
    downgrade=downgrade,
)
