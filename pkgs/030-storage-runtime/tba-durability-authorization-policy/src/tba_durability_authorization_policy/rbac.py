"""Scoped normalized role and group operations. The caller owns the transaction."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update
from tba_durability_identity.bindings import bind_operations, durable_op
from tba_storage_authorization_policy.tables import (
    AuthorizationGroup,
    AuthorizationGroupMembership,
    Role,
    RoleGrant,
    RolePermission,
)
from tigrbl import deriveTableSpec

from ._rbac_queries import (
    groups,
    members,
    roles,
    grants,
    permissions,
    _scope,
    _one,
    _active,
    _member,
    reconcile_legacy_roles,
    permission_facts,
)


async def _create(session, tenant_id, table, name, identifier):
    if not name.strip() or len(name) > 255:
        raise ValueError("invalid name")
    key = UUID(identifier) if identifier else uuid4()
    await session.execute(
        insert(table).values(
            id=key, name=name.strip(), tenant_id=tenant_id, status="active"
        )
    )
    return key.hex


async def create_group(
    session, tenant_id, name: str, *, identifier: str | None = None
) -> str:
    return await _create(session, tenant_id, groups, name, identifier)


async def create_role(
    session, tenant_id, name: str, *, identifier: str | None = None
) -> str:
    return await _create(session, tenant_id, roles, name, identifier)


async def _update(session, tenant_id, table, key, **changes):
    if "name" in changes and not 0 < len(changes["name"].strip()) <= 255:
        raise ValueError("invalid name")
    await _one(
        session,
        update(table)
        .where(
            _scope(tenant_id, table),
            table.c.id == UUID(key),
            table.c.status == "active",
        )
        .values(**changes)
        .returning(table.c.id),
    )


async def update_group(session, tenant_id, group_id: str, name: str):
    await _update(session, tenant_id, groups, group_id, name=name.strip())


async def retire_group(session, tenant_id, group_id: str):
    await _update(session, tenant_id, groups, group_id, status="retired")


async def update_role(session, tenant_id, role_id: str, name: str):
    await _update(session, tenant_id, roles, role_id, name=name.strip())


async def retire_role(session, tenant_id, role_id: str):
    await _update(session, tenant_id, roles, role_id, status="retired")


async def add_group_member(session, tenant_id, group_id: str, principal_id: str):
    await _member(session, tenant_id, principal_id)
    group = await _active(session, tenant_id, groups, group_id)
    if (
        await session.execute(
            select(members.c.id).where(
                _scope(tenant_id, members),
                members.c.group_id == group.id.hex,
                members.c.principal_id == principal_id,
            )
        )
    ).first():
        raise PermissionError("duplicate assignment")
    await session.execute(
        insert(members).values(
            tenant_id=tenant_id,
            group_id=group.id.hex,
            principal_id=principal_id,
            status="active",
        )
    )


async def remove_group_member(session, tenant_id, group_id: str, principal_id: str):
    group = await _active(session, tenant_id, groups, group_id)
    await _one(
        session,
        delete(members)
        .where(
            _scope(tenant_id, members),
            members.c.group_id == group.id.hex,
            members.c.principal_id == principal_id,
        )
        .returning(members.c.id),
    )


async def grant_permission(session, tenant_id, role_id: str, action: str):
    if not action.strip():
        raise ValueError("action required")
    role = await _active(session, tenant_id, roles, role_id)
    if (
        await session.execute(
            select(permissions.c.id).where(
                _scope(tenant_id, permissions),
                permissions.c.role_id == role.id.hex,
                permissions.c.action_key == action,
            )
        )
    ).first():
        raise PermissionError("duplicate assignment")
    await session.execute(
        insert(permissions).values(
            tenant_id=tenant_id,
            role_id=role.id.hex,
            action_key=action,
            effect="allow",
        )
    )


async def revoke_permission(session, tenant_id, role_id: str, action: str):
    role = await _active(session, tenant_id, roles, role_id)
    await _one(
        session,
        delete(permissions)
        .where(
            _scope(tenant_id, permissions),
            permissions.c.role_id == role.id.hex,
            permissions.c.action_key == action,
            permissions.c.effect == "allow",
        )
        .returning(permissions.c.id),
    )


async def grant_role(session, tenant_id, role_id: str, principal_id: str):
    await _member(session, tenant_id, principal_id)
    role = await _active(session, tenant_id, roles, role_id)
    key = uuid4()
    if (
        await session.execute(
            select(grants.c.id).where(
                _scope(tenant_id, grants),
                grants.c.role_id == role.id.hex,
                grants.c.principal_id == principal_id,
                grants.c.resource_type == "tenant",
                grants.c.resource_id == tenant_id,
                grants.c.revoked_at.is_(None),
            )
        )
    ).first():
        raise PermissionError("duplicate assignment")
    await session.execute(
        insert(grants).values(
            id=key,
            tenant_id=tenant_id,
            role_id=role.id.hex,
            principal_id=principal_id,
            principal_type="user",
            resource_type="tenant",
            resource_id=tenant_id,
        )
    )
    return key.hex


async def revoke_role(session, tenant_id, grant_id: str):
    await _one(
        session,
        update(grants)
        .where(
            _scope(tenant_id, grants),
            grants.c.id == UUID(grant_id),
            grants.c.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC).isoformat())
        .returning(grants.c.id),
    )


async def replace_direct_actions(
    session, tenant_id, principal_id: str, actions: frozenset[str]
):
    """Replace only the principal's provisioning role, preserving other grants."""
    import json
    from uuid import NAMESPACE_URL, uuid5

    await _member(session, tenant_id, principal_id)
    key = uuid5(NAMESPACE_URL, json.dumps(["tba:direct", tenant_id, principal_id]))
    role = (await session.execute(select(roles).where(roles.c.id == key))).one_or_none()
    if role is None:
        await create_role(session, tenant_id, "direct-" + key.hex, identifier=key.hex)
        await grant_role(session, tenant_id, key.hex, principal_id)
    else:
        await _active(session, tenant_id, roles, key.hex)
        await _one(
            session,
            select(grants).where(
                _scope(tenant_id, grants),
                grants.c.role_id == key.hex,
                grants.c.principal_id == principal_id,
                grants.c.revoked_at.is_(None),
            ),
        )
        await session.execute(
            delete(permissions).where(
                _scope(tenant_id, permissions), permissions.c.role_id == key.hex
            )
        )
    if actions:
        if any(not a.strip() or len(a) > 255 or "*" in a for a in actions):
            raise ValueError("explicit actions required")
        await session.execute(
            insert(permissions),
            [
                dict(
                    tenant_id=tenant_id,
                    role_id=key.hex,
                    action_key=a,
                    effect="allow",
                )
                for a in sorted(actions)
            ],
        )


async def list_groups(session, tenant_id):
    return (
        await session.execute(
            select(groups).where(_scope(tenant_id, groups)).order_by(groups.c.id)
        )
    ).all()


async def group_members(session, tenant_id, group_id: str):
    group = await _active(session, tenant_id, groups, group_id)
    return tuple(
        (
            await session.execute(
                select(members.c.principal_id)
                .where(
                    _scope(tenant_id, members),
                    members.c.group_id == group.id.hex,
                    members.c.status == "active",
                )
                .order_by(members.c.principal_id)
            )
        ).scalars()
    )


AuthorizationGroupRuntimeSpec = deriveTableSpec(
    AuthorizationGroup,
    ops=(
        durable_op(create_group),
        durable_op(update_group),
        durable_op(retire_group),
        durable_op(list_groups, read=True),
    ),
)

RoleRuntimeSpec = deriveTableSpec(
    Role,
    ops=(
        durable_op(create_role),
        durable_op(update_role),
        durable_op(retire_role),
    ),
)

AuthorizationGroupMembershipRuntimeSpec = deriveTableSpec(
    AuthorizationGroupMembership,
    ops=(
        durable_op(add_group_member),
        durable_op(remove_group_member),
        durable_op(group_members, read=True),
    ),
)

RolePermissionRuntimeSpec = deriveTableSpec(
    RolePermission,
    ops=(
        durable_op(grant_permission),
        durable_op(revoke_permission),
    ),
)

RoleGrantRuntimeSpec = deriveTableSpec(
    RoleGrant,
    ops=(
        durable_op(reconcile_legacy_roles),
        durable_op(grant_role),
        durable_op(revoke_role),
        durable_op(permission_facts, read=True),
        durable_op(replace_direct_actions),
    ),
)

RUNTIME_SPECS = (
    AuthorizationGroupRuntimeSpec,
    RoleRuntimeSpec,
    AuthorizationGroupMembershipRuntimeSpec,
    RolePermissionRuntimeSpec,
    RoleGrantRuntimeSpec,
)


def bind_policy(session, tenant_id):
    if not tenant_id or not tenant_id.strip():
        raise ValueError("tenant_id required")
    return bind_operations(
        session,
        RUNTIME_SPECS,
        (
            reconcile_legacy_roles,
            create_group,
            create_role,
            update_group,
            retire_group,
            update_role,
            retire_role,
            add_group_member,
            remove_group_member,
            grant_permission,
            revoke_permission,
            grant_role,
            revoke_role,
            permission_facts,
            replace_direct_actions,
            list_groups,
            group_members,
        ),
        tenant_id=tenant_id,
    )
