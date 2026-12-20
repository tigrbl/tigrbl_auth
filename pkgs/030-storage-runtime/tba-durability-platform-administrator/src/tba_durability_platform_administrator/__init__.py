"""Persistence for platform administrator enrollments."""

from uuid import UUID

from tba_concrete_administrator_identity.platform import PlatformAdministratorIdentity
from tba_contracts_identity.scoped_identities import IdentityConflict
from tba_durability_identity import scoped_records as records
from tba_durability_identity.bindings import bind_operations, durable_op
from tba_storage_platform_administrator import PlatformAdministratorEnrollment
from tba_storage_principals.tables import Principal
from tigrbl import deriveTableSpec

TABLE = PlatformAdministratorEnrollment.__table__


def _identity(row):
    if row is None:
        return None
    return PlatformAdministratorIdentity(
        str(row["id"]),
        row["platform_instance_id"],
        str(row["principal_id"]),
        row["status"],
    )


async def enroll(session, platform_instance_id: str, principal_id: UUID):
    async def validate(session, values):
        principal = await records.lock_record(
            session, Principal.__table__, id=principal_id
        )
        if (
            principal is None
            or principal["principal_kind"] != "user"
            or principal["status"] != "active"
        ):
            raise IdentityConflict("an active human principal is required")

    return _identity(
        await records.create(
            session,
            TABLE,
            validate,
            platform_instance_id=platform_instance_id,
            principal_id=principal_id,
            status="active",
        )
    )


async def list_administrators(session, platform_instance_id: str):
    return [
        _identity(row)
        for row in await records.list_rows(
            session, TABLE, platform_instance_id=platform_instance_id
        )
    ]


async def read_administrator(
    session, platform_instance_id: str, administrator_id: UUID
):
    return _identity(
        await records.get(
            session,
            TABLE,
            platform_instance_id=platform_instance_id,
            id=administrator_id,
        )
    )


async def set_status(
    session, platform_instance_id: str, administrator_id: UUID, status: str
):
    from sqlalchemy import select

    if status not in {"active", "revoked", "suspended"}:
        raise IdentityConflict("invalid administrator status")
    # Lock in deterministic order so concurrent removals cannot both pass.
    rows = (
        await session.execute(
            select(TABLE.c.id, TABLE.c.status)
            .where(TABLE.c.platform_instance_id == platform_instance_id)
            .order_by(TABLE.c.id)
            .with_for_update()
        )
    ).all()
    active = {row.id for row in rows if row.status == "active"}
    if status != "active" and active == {administrator_id}:
        raise IdentityConflict("cannot remove the last active administrator")
    return _identity(
        await records.transition(
            session,
            TABLE,
            {"platform_instance_id": platform_instance_id},
            administrator_id,
            status,
        )
    )


PlatformAdministratorEnrollmentRuntimeSpec = deriveTableSpec(
    PlatformAdministratorEnrollment,
    ops=(
        durable_op(enroll),
        durable_op(list_administrators, read=True),
        durable_op(read_administrator, read=True),
        durable_op(set_status),
    ),
)

RUNTIME_SPECS = (PlatformAdministratorEnrollmentRuntimeSpec,)


def bind_operations_for_session(session):
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            enroll,
            list_administrators,
            read_administrator,
            set_status,
        ),
    )
