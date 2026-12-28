"""Tenant-scoped RBAC queries, reconciliation and grant facts."""

from uuid import UUID

from sqlalchemy import insert, select, update
from tba_durability_identity.memberships import table as memberships
from tba_storage_authorization_policy.tables import (
    AuthorizationGroup,
    AuthorizationGroupMembership,
    Role,
    RoleGrant,
    RolePermission,
)

groups = AuthorizationGroup.__table__
members = AuthorizationGroupMembership.__table__
roles = Role.__table__
grants = RoleGrant.__table__
permissions = RolePermission.__table__


def _scope(tenant_id, table):
    return table.c.tenant_id == tenant_id


async def _one(session, statement):
    row = (await session.execute(statement)).one_or_none()
    if row is None:
        raise PermissionError("invalid tenant policy target")
    return row


async def _active(session, tenant_id, table, key):
    return await _one(
        session,
        select(table)
        .where(
            _scope(tenant_id, table),
            table.c.id == UUID(key),
            table.c.status == "active",
        )
        .with_for_update(),
    )


async def _member(session, tenant_id, principal_id):
    await _one(
        session,
        select(memberships)
        .where(
            _scope(tenant_id, memberships),
            memberships.c.principal_id == principal_id,
            memberships.c.status == "active",
        )
        .with_for_update(),
    )


async def reconcile_legacy_roles(session, tenant_id):
    """Consume tenant JSON once, preserving revocations and rejecting divergent facts."""
    from .legacy import normalize_legacy_authorization

    if not tenant_id or not tenant_id.strip():
        raise ValueError("tenant required")

    async def locked(table):
        rows = await session.execute(
            select(table)
            .where(_scope(tenant_id, table))
            .order_by(table.c.id)
            .with_for_update()
        )
        return rows.mappings().all()

    tenant_members = await locked(memberships)
    tenant_roles = await locked(roles)
    legacy = normalize_legacy_authorization(
        roles=[{**row, "id": row["id"].hex} for row in tenant_roles],
        memberships=tenant_members,
    )
    existing = {
        (row["role_id"], row["action_key"], row["effect"])
        for row in await locked(permissions)
    }
    expected = set(legacy.role_permissions)
    for role in tenant_roles:
        key = role["id"].hex
        current = {f for f in existing if f[0] == key}
        pending = {f for f in expected if f[0] == key}
        if pending and current and pending != current:
            raise ValueError("conflicting normalized permissions")
    # Any prior assignment, including a revoked or conditional one, blocks widening.
    assigned = {
        (row["principal_id"], row["role_id"])
        for row in await locked(grants)
        if row["principal_type"] == "user"
        and row["resource_type"] == "tenant"
        and row["resource_id"] == tenant_id
    }
    for role_id, action, effect in sorted(expected - existing):
        await session.execute(
            insert(permissions).values(
                tenant_id=tenant_id, role_id=role_id, action_key=action, effect=effect
            )
        )
    count = 0
    for fact in legacy.role_grants:
        key = (fact.principal_id, fact.role_id)
        if key in assigned:
            continue
        await session.execute(
            insert(grants).values(
                tenant_id=tenant_id,
                role_id=fact.role_id,
                principal_id=fact.principal_id,
                principal_type="user",
                resource_type="tenant",
                resource_id=tenant_id,
            )
        )
        assigned.add(key)
        count += 1
    for row in tenant_members:
        if row["roles"]:
            await session.execute(
                update(memberships)
                .where(memberships.c.id == row["id"], _scope(tenant_id, memberships))
                .values(roles=[])
            )
    for row in tenant_roles:
        if row["permissions"] or row["denied_permissions"]:
            await session.execute(
                update(roles)
                .where(roles.c.id == row["id"], _scope(tenant_id, roles))
                .values(permissions=[], denied_permissions=[])
            )
    return len(expected - existing), count


async def permission_facts(session, tenant_id, principal_id: str):
    if not principal_id or not tenant_id:
        raise ValueError("tenant and principal required")
    await _one(
        session,
        select(memberships).where(
            _scope(tenant_id, memberships),
            memberships.c.principal_id == principal_id,
            memberships.c.status == "active",
        ),
    )
    active = (
        await session.execute(
            select(grants).where(
                _scope(tenant_id, grants),
                grants.c.principal_type == "user",
                grants.c.principal_id == principal_id,
                grants.c.resource_type == "tenant",
                grants.c.resource_id == tenant_id,
                grants.c.revoked_at.is_(None),
            )
        )
    ).all()
    facts = []
    for grant in active:
        role = (
            await session.execute(
                select(roles).where(
                    _scope(tenant_id, roles),
                    roles.c.id == UUID(grant.role_id),
                    roles.c.status == "active",
                )
            )
        ).one_or_none()
        if role is None:
            continue
        for row in await session.execute(
            select(permissions).where(
                _scope(tenant_id, permissions), permissions.c.role_id == grant.role_id
            )
        ):
            facts.append(
                (
                    row.action_key,
                    row.effect,
                    grant.conditions,
                    grant.valid_from,
                    grant.expires_at,
                )
            )
    return tuple(facts)
