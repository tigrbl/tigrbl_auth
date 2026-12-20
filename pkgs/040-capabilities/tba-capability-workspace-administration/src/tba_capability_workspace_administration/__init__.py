"""Scoped workspace administration over the canonical tenant record."""

from uuid import UUID

from tba_capability_identity_administration.memberships import MembershipAdministration
from tba_capability_tenant_administration.scoped import (
    ScopedTenantAdministration,
    ScopedTenantOperations,
)
from tba_concrete_capability import Capability
from tba_concrete_workspace_identity import WorkspaceIdentity
from tba_contracts_identity.admin_tenants import AdminTenantCreate, AdminTenantUpdate
from tba_contracts_identity.capabilities import (
    CapabilityDefinition,
    CapabilityOperation,
)
from tba_contracts_identity.principals.memberships import MembershipOperations
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
)


class WorkspaceAdministrationCapability(
    ScopedTenantAdministration, MembershipAdministration, Capability
):
    def __init__(
        self,
        operations: ScopedTenantOperations | None,
        authorize: IdentityAuthorizer,
        platform_instance_id: str,
        *,
        memberships: MembershipOperations | None = None,
    ):
        if not platform_instance_id:
            raise ValueError("platform instance required")
        self.memberships = memberships
        self._bound = operations
        self.authorize = authorize
        super().__init__(
            CapabilityDefinition("identity-admin.workspaces", "1.0"),
            operations={
                **self.membership_operations(),
                "create_workspace": CapabilityOperation(
                    target=self.create_workspace
                    if callable(getattr(operations, "create_tenant", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "list_workspaces": CapabilityOperation(
                    target=self.list_workspaces
                    if callable(getattr(operations, "list_tenants", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "read_workspace": CapabilityOperation(
                    target=self.read_workspace
                    if callable(getattr(operations, "read_tenant", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "update_workspace": CapabilityOperation(
                    target=self.update_workspace
                    if callable(getattr(operations, "update_tenant", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "retire_workspace": CapabilityOperation(
                    target=self.retire_workspace
                    if callable(getattr(operations, "retire_tenant", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
            },
        )
        self.platform = IdentityScope("platform", platform_instance_id)

    async def create_workspace(self, actor_id: str, spec: AdminTenantCreate):
        return WorkspaceIdentity.from_tenant(await self.create_tenant(actor_id, spec))

    async def list_workspaces(self, actor_id: str):
        return [
            WorkspaceIdentity.from_tenant(row)
            for row in await self.list_tenants(actor_id)
        ]

    async def read_workspace(self, actor_id: str, workspace_id: UUID):
        result = await self.read_tenant(actor_id, workspace_id)
        return WorkspaceIdentity.from_tenant(result) if result else None

    async def update_workspace(
        self, actor_id: str, workspace_id: UUID, spec: AdminTenantUpdate
    ):
        result = await self.update_tenant(actor_id, workspace_id, spec)
        return WorkspaceIdentity.from_tenant(result) if result else None

    async def retire_workspace(self, actor_id: str, workspace_id: UUID):
        result = await self.retire_tenant(actor_id, workspace_id)
        return WorkspaceIdentity.from_tenant(result) if result else None
