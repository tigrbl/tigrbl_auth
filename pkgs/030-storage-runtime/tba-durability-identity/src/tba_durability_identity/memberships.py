"""Tenant membership operations on the caller's transaction."""

from sqlalchemy import select, update
from tba_contracts_identity.principals import TenantMembership, TenantMembershipStatus
from tba_storage_principals.tables import TenantMembership as Record
from tigrbl import deriveTableSpec

from tba_durability_identity.bindings import bind_operations, durable_op

table = Record.__table__


def _model(row):
    return TenantMembership(row.tenant_id, row.principal_id, (), row.status)


async def list_memberships(session, tenant_id: str) -> tuple[TenantMembership, ...]:
    if not tenant_id:
        raise ValueError("tenant required")
    rows = await session.execute(
        select(table)
        .where(table.c.tenant_id == tenant_id)
        .order_by(table.c.principal_id)
    )
    return tuple(_model(row) for row in rows)


async def read_membership(
    session, tenant_id: str, principal_id: str
) -> TenantMembership:
    row = (
        await session.execute(
            select(table).where(
                table.c.tenant_id == tenant_id, table.c.principal_id == principal_id
            )
        )
    ).one_or_none()
    if row is None:
        raise PermissionError("unknown membership")
    return _model(row)


async def grant_membership(
    session, tenant_id: str, principal_id: str
) -> TenantMembership:
    member = TenantMembership(tenant_id, principal_id)
    current = (
        await session.execute(
            select(table)
            .where(table.c.tenant_id == tenant_id, table.c.principal_id == principal_id)
            .with_for_update()
        )
    ).one_or_none()
    if current is not None:
        if current.status != "active":
            raise PermissionError("membership lifecycle operation required")
        return _model(current)
    await session.execute(
        table.insert().values(
            tenant_id=tenant_id,
            principal_id=principal_id,
            status="active",
        )
    )
    return member


async def _transition(session, tenant_id, principal_id, allowed, status):
    if not tenant_id or not principal_id:
        raise ValueError("tenant and principal required")
    row = (
        await session.execute(
            update(table)
            .where(
                table.c.tenant_id == tenant_id,
                table.c.principal_id == principal_id,
                table.c.status.in_(allowed),
            )
            .values(status=status.value)
            .returning(*table.c)
        )
    ).one_or_none()
    if row is None:
        raise PermissionError("invalid tenant membership transition")
    return _model(row)


async def suspend_membership(
    session, tenant_id: str, principal_id: str
) -> TenantMembership:
    return await _transition(
        session, tenant_id, principal_id, ("active",), TenantMembershipStatus.SUSPENDED
    )


async def reinstate_membership(
    session, tenant_id: str, principal_id: str
) -> TenantMembership:
    return await _transition(
        session, tenant_id, principal_id, ("suspended",), TenantMembershipStatus.ACTIVE
    )


async def revoke_membership(
    session, tenant_id: str, principal_id: str
) -> TenantMembership:
    return await _transition(
        session,
        tenant_id,
        principal_id,
        ("active", "suspended"),
        TenantMembershipStatus.REVOKED,
    )


TenantMembershipRuntimeSpec = deriveTableSpec(
    Record,
    ops=(
        durable_op(list_memberships, read=True),
        durable_op(read_membership, read=True),
        durable_op(grant_membership),
        durable_op(suspend_membership),
        durable_op(reinstate_membership),
        durable_op(revoke_membership),
    ),
)

RUNTIME_SPECS = (TenantMembershipRuntimeSpec,)


def bind_memberships(session):
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            list_memberships,
            read_membership,
            grant_membership,
            suspend_membership,
            reinstate_membership,
            revoke_membership,
        ),
    )
