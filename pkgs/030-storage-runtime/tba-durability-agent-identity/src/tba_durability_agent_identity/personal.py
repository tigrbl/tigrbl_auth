"""Personal agents are account-scoped principals without a tenant assignment."""

from uuid import UUID, uuid4

from sqlalchemy import select, update
from tba_durability_identity.bindings import bind_operations, durable_op
from tba_storage_principals.tables import Principal
from tigrbl import deriveTableSpec

table = Principal.__table__


def _scope(owner):
    return (
        (table.c.principal_kind == "agent_identity")
        & table.c.tenant_id.is_(None)
        & (table.c.external_provider == "personal-agent")
        & (table.c.external_ref == owner)
    )


async def register(
    session, owner, name: str, *, identifier: UUID | None = None, status: str = "active"
):
    if not 0 < len(name.strip()) <= 255 or status not in {
        "active",
        "suspended",
        "revoked",
    }:
        raise ValueError("invalid agent")
    key = identifier or uuid4()
    await session.execute(
        table.insert().values(
            id=key,
            principal_kind="agent_identity",
            subject=f"urn:tba:agent:{key}",
            display_name=name.strip(),
            status=status,
            external_provider="personal-agent",
            external_ref=owner,
        )
    )
    return key


async def list_agents(session, owner):
    return (
        await session.execute(select(table).where(_scope(owner)).order_by(table.c.id))
    ).all()


async def _change(session, owner, agent_id, source, status):
    changed = await session.execute(
        update(table)
        .where(_scope(owner), table.c.id == agent_id, table.c.status.in_(source))
        .values(status=status)
        .returning(table.c.id)
    )
    if changed.one_or_none() is None:
        raise PermissionError("invalid agent transition")


async def suspend(session, owner, agent_id: UUID):
    await _change(session, owner, agent_id, ("active",), "suspended")


async def reinstate(session, owner, agent_id: UUID):
    await _change(session, owner, agent_id, ("suspended",), "active")


async def revoke(session, owner, agent_id: UUID):
    await _change(session, owner, agent_id, ("active", "suspended"), "revoked")


PrincipalRuntimeSpec = deriveTableSpec(
    Principal,
    ops=(
        durable_op(register),
        durable_op(list_agents, read=True),
        durable_op(suspend),
        durable_op(reinstate),
        durable_op(revoke),
    ),
)

RUNTIME_SPECS = (PrincipalRuntimeSpec,)


def bind_personal_agents(session, owner):
    if not owner or not owner.strip():
        raise ValueError("owner required")
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            register,
            list_agents,
            suspend,
            reinstate,
            revoke,
        ),
        owner=owner,
    )
