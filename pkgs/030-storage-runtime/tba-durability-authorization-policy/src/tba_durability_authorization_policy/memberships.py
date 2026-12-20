"""Tenant membership operations on the caller's transaction."""

from sqlalchemy import select, update

from tba_contracts_identity.principals import TenantMembership, TenantMembershipStatus
from tba_storage_authorization_policy.tables import TenantMembership as Record


table = Record.__table__


def _model(row):
    return TenantMembership(
        row.tenant_id, row.principal_id, tuple(row.roles or ()), row.status
    )


class TenantMembershipOperations:
    def __init__(self, connection):
        self.connection = connection

    async def list_memberships(self, tenant_id: str) -> tuple[TenantMembership, ...]:
        if not tenant_id:
            raise ValueError("tenant required")
        rows = await self.connection.execute(
            select(table)
            .where(table.c.tenant_id == tenant_id)
            .order_by(table.c.principal_id)
        )
        return tuple(_model(row) for row in rows)

    async def read_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        row = (
            await self.connection.execute(
                select(table).where(
                    table.c.tenant_id == tenant_id, table.c.principal_id == principal_id
                )
            )
        ).one_or_none()
        if row is None:
            raise PermissionError("unknown membership")
        return _model(row)

    async def grant_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        member = TenantMembership(tenant_id, principal_id)
        await self.connection.execute(
            table.insert().values(
                tenant_id=tenant_id,
                principal_id=principal_id,
                roles=[],
                status="active",
            )
        )
        return member

    async def _transition(self, tenant_id, principal_id, allowed, status):
        if not tenant_id or not principal_id:
            raise ValueError("tenant and principal required")
        row = (
            await self.connection.execute(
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
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        return await self._transition(
            tenant_id, principal_id, ("active",), TenantMembershipStatus.SUSPENDED
        )

    async def reinstate_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        return await self._transition(
            tenant_id, principal_id, ("suspended",), TenantMembershipStatus.ACTIVE
        )

    async def revoke_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        return await self._transition(
            tenant_id,
            principal_id,
            ("active", "suspended"),
            TenantMembershipStatus.REVOKED,
        )
