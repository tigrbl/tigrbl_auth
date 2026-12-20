"""Scoped normalized role and group operations. The caller owns the transaction."""

from datetime import UTC, datetime
from uuid import UUID, uuid4
from sqlalchemy import insert, select, update, delete
from tba_storage_authorization_policy.tables import (
    AuthorizationGroup,
    AuthorizationGroupMembership,
    Role,
    RoleGrant,
    RolePermission,
)
from .memberships import table as memberships

groups = AuthorizationGroup.__table__
members = AuthorizationGroupMembership.__table__
roles = Role.__table__
grants = RoleGrant.__table__
permissions = RolePermission.__table__


class TenantPolicyOperations:
    def __init__(self, connection, tenant_id: str):
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant required")
        self.db = connection
        self.tenant = tenant_id

    def _scope(self, table):
        return table.c.tenant_id == self.tenant

    async def _one(self, statement):
        row = (await self.db.execute(statement)).one_or_none()
        if row is None:
            raise PermissionError("invalid tenant policy target")
        return row

    async def _active(self, table, key):
        return await self._one(
            select(table)
            .where(
                self._scope(table), table.c.id == UUID(key), table.c.status == "active"
            )
            .with_for_update()
        )

    async def _member(self, principal_id):
        await self._one(
            select(memberships)
            .where(
                self._scope(memberships),
                memberships.c.principal_id == principal_id,
                memberships.c.status == "active",
            )
            .with_for_update()
        )

    async def _create(self, table, name, identifier):
        if not name.strip() or len(name) > 255:
            raise ValueError("invalid name")
        key = UUID(identifier) if identifier else uuid4()
        await self.db.execute(
            insert(table).values(
                id=key, name=name.strip(), tenant_id=self.tenant, status="active"
            )
        )
        return key.hex

    async def create_group(self, name: str, *, identifier: str | None = None) -> str:
        return await self._create(groups, name, identifier)

    async def create_role(self, name: str, *, identifier: str | None = None) -> str:
        return await self._create(roles, name, identifier)

    async def _update(self, table, key, **changes):
        if "name" in changes and not 0 < len(changes["name"].strip()) <= 255:
            raise ValueError("invalid name")
        await self._one(
            update(table)
            .where(
                self._scope(table), table.c.id == UUID(key), table.c.status == "active"
            )
            .values(**changes)
            .returning(table.c.id)
        )

    async def update_group(self, group_id: str, name: str):
        await self._update(groups, group_id, name=name.strip())

    async def retire_group(self, group_id: str):
        await self._update(groups, group_id, status="retired")

    async def update_role(self, role_id: str, name: str):
        await self._update(roles, role_id, name=name.strip())

    async def retire_role(self, role_id: str):
        await self._update(roles, role_id, status="retired")

    async def add_group_member(self, group_id: str, principal_id: str):
        await self._member(principal_id)
        group = await self._active(groups, group_id)
        if (
            await self.db.execute(
                select(members.c.id).where(
                    self._scope(members),
                    members.c.group_id == group.id.hex,
                    members.c.principal_id == principal_id,
                )
            )
        ).first():
            raise PermissionError("duplicate assignment")
        await self.db.execute(
            insert(members).values(
                tenant_id=self.tenant,
                group_id=group.id.hex,
                principal_id=principal_id,
                status="active",
            )
        )

    async def remove_group_member(self, group_id: str, principal_id: str):
        group = await self._active(groups, group_id)
        await self._one(
            delete(members)
            .where(
                self._scope(members),
                members.c.group_id == group.id.hex,
                members.c.principal_id == principal_id,
            )
            .returning(members.c.id)
        )

    async def grant_permission(self, role_id: str, action: str):
        if not action.strip():
            raise ValueError("action required")
        role = await self._active(roles, role_id)
        if (
            await self.db.execute(
                select(permissions.c.id).where(
                    self._scope(permissions),
                    permissions.c.role_id == role.id.hex,
                    permissions.c.action_key == action,
                )
            )
        ).first():
            raise PermissionError("duplicate assignment")
        await self.db.execute(
            insert(permissions).values(
                tenant_id=self.tenant,
                role_id=role.id.hex,
                action_key=action,
                effect="allow",
            )
        )

    async def revoke_permission(self, role_id: str, action: str):
        role = await self._active(roles, role_id)
        await self._one(
            delete(permissions)
            .where(
                self._scope(permissions),
                permissions.c.role_id == role.id.hex,
                permissions.c.action_key == action,
                permissions.c.effect == "allow",
            )
            .returning(permissions.c.id)
        )

    async def grant_role(self, role_id: str, principal_id: str):
        await self._member(principal_id)
        role = await self._active(roles, role_id)
        key = uuid4()
        if (
            await self.db.execute(
                select(grants.c.id).where(
                    self._scope(grants),
                    grants.c.role_id == role.id.hex,
                    grants.c.principal_id == principal_id,
                    grants.c.resource_type == "tenant",
                    grants.c.resource_id == self.tenant,
                    grants.c.revoked_at.is_(None),
                )
            )
        ).first():
            raise PermissionError("duplicate assignment")
        await self.db.execute(
            insert(grants).values(
                id=key,
                tenant_id=self.tenant,
                role_id=role.id.hex,
                principal_id=principal_id,
                principal_type="user",
                resource_type="tenant",
                resource_id=self.tenant,
            )
        )
        return key.hex

    async def revoke_role(self, grant_id: str):
        await self._one(
            update(grants)
            .where(
                self._scope(grants),
                grants.c.id == UUID(grant_id),
                grants.c.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC).isoformat())
            .returning(grants.c.id)
        )

    async def effective_actions(self, principal_id: str) -> frozenset[str]:
        await self._member(principal_id)
        active = (
            await self.db.execute(
                select(grants).where(
                    self._scope(grants),
                    grants.c.principal_type == "user",
                    grants.c.principal_id == principal_id,
                    grants.c.resource_type == "tenant",
                    grants.c.resource_id == self.tenant,
                    grants.c.revoked_at.is_(None),
                )
            )
        ).all()
        allowed, denied = set(), set()
        for grant in active:
            if grant.conditions or grant.valid_from or grant.expires_at:
                raise PermissionError(
                    "conditional grant requires a configured evaluator"
                )
            role = (
                await self.db.execute(
                    select(roles).where(
                        self._scope(roles),
                        roles.c.id == UUID(grant.role_id),
                        roles.c.status == "active",
                    )
                )
            ).one_or_none()
            if role is None:
                continue
            for row in await self.db.execute(
                select(permissions).where(
                    self._scope(permissions), permissions.c.role_id == grant.role_id
                )
            ):
                (allowed if row.effect == "allow" else denied).add(row.action_key)
        return frozenset(allowed - denied)

    async def replace_direct_actions(self, principal_id: str, actions: frozenset[str]):
        """Replace only the principal's provisioning role, preserving other grants."""
        from uuid import uuid5, NAMESPACE_URL
        import json

        await self._member(principal_id)
        key = uuid5(
            NAMESPACE_URL, json.dumps(["tba:direct", self.tenant, principal_id])
        )
        role = (
            await self.db.execute(select(roles).where(roles.c.id == key))
        ).one_or_none()
        if role is None:
            await self.create_role("direct-" + key.hex, identifier=key.hex)
            await self.grant_role(key.hex, principal_id)
        else:
            await self._active(roles, key.hex)
            await self._one(
                select(grants).where(
                    self._scope(grants),
                    grants.c.role_id == key.hex,
                    grants.c.principal_id == principal_id,
                    grants.c.revoked_at.is_(None),
                )
            )
            await self.db.execute(
                delete(permissions).where(
                    self._scope(permissions), permissions.c.role_id == key.hex
                )
            )
        if actions:
            if any(not a.strip() or len(a) > 255 or "*" in a for a in actions):
                raise ValueError("explicit actions required")
            await self.db.execute(
                insert(permissions),
                [
                    dict(
                        tenant_id=self.tenant,
                        role_id=key.hex,
                        action_key=a,
                        effect="allow",
                    )
                    for a in sorted(actions)
                ],
            )

    async def list_groups(self):
        return (
            await self.db.execute(
                select(groups).where(self._scope(groups)).order_by(groups.c.id)
            )
        ).all()

    async def group_members(self, group_id: str):
        group = await self._active(groups, group_id)
        return tuple(
            (
                await self.db.execute(
                    select(members.c.principal_id)
                    .where(
                        self._scope(members),
                        members.c.group_id == group.id.hex,
                        members.c.status == "active",
                    )
                    .order_by(members.c.principal_id)
                )
            ).scalars()
        )
