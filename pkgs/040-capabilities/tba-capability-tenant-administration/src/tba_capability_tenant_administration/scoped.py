"""Scoped tenant lifecycle for the workspace carrier and its permission vocabulary."""

from typing import Protocol
from uuid import UUID

from tba_contracts_identity.admin_tenants import AdminTenantCreate, AdminTenantUpdate
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
    identity_name,
    require_identity_permission,
)


class ScopedTenantOperations(Protocol):
    async def retire_tenant(self, tenant_id: UUID): ...
    async def list_tenants(self): ...
    async def read_tenant(self, tenant_id: UUID): ...
    async def create_tenant(self, spec: AdminTenantCreate): ...
    async def update_tenant(self, tenant_id: UUID, spec: AdminTenantUpdate): ...


class ScopedTenantAdministration:
    _bound: ScopedTenantOperations
    platform: IdentityScope
    authorize: IdentityAuthorizer

    async def create_tenant(self, actor_id: str, spec: AdminTenantCreate):
        await require_identity_permission(
            self.authorize, actor_id, "platform.workspaces.create", self.platform
        )
        for value in (spec.name, spec.email, spec.slug):
            identity_name(value)
        return await self._bound.create_tenant(spec)

    async def list_tenants(self, actor_id: str):
        await require_identity_permission(
            self.authorize, actor_id, "platform.workspaces.list", self.platform
        )
        return await self._bound.list_tenants()

    async def read_tenant(self, actor_id: str, tenant_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.read",
            IdentityScope("workspace", str(tenant_id)),
        )
        result = await self._bound.read_tenant(tenant_id)
        return result

    async def update_tenant(
        self, actor_id: str, tenant_id: UUID, spec: AdminTenantUpdate
    ):
        if spec.is_active is not None:
            raise ValueError(
                "use the workspace lifecycle operation to retire a workspace"
            )
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.update",
            IdentityScope("workspace", str(tenant_id)),
        )
        for value in (spec.name, spec.email, spec.slug):
            if value is not None:
                identity_name(value)
        result = await self._bound.update_tenant(tenant_id, spec)
        return result

    async def retire_tenant(self, actor_id: str, tenant_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.retire",
            IdentityScope("workspace", str(tenant_id)),
        )
        result = await self._bound.retire_tenant(tenant_id)
        return result
