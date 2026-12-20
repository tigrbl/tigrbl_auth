"""Scoped workspace administration over the canonical tenant record."""

from uuid import UUID
from tba_contracts_identity.principals import TenantMembership
from tba_contracts_identity.principals.memberships import MembershipOperations

from tba_concrete_capability import Capability
from tba_contracts_identity.capabilities import (
    CapabilityDefinition,
    CapabilityOperation,
)

from tba_concrete_workspace_identity import WorkspaceIdentity
from tba_contracts_identity.admin_tenants import AdminTenantCreate, AdminTenantUpdate
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
    identity_name,
    require_identity_permission,
)
from tba_durability_workspace_identity import WorkspaceRepository


class WorkspaceAdministrationCapability(Capability):
    def __init__(
        self,
        repository: WorkspaceRepository,
        authorize: IdentityAuthorizer,
        platform_instance_id: str,
        *,
        memberships: MembershipOperations | None = None,
    ):
        if not platform_instance_id:
            raise ValueError("platform instance required")
        self.memberships = memberships
        self.repository = repository
        self.authorize = authorize
        super().__init__(
            CapabilityDefinition("identity-admin.workspaces", "1.0"),
            operations={
                "list_memberships": CapabilityOperation(
                    target=self.list_memberships
                    if callable(getattr(memberships, "list_memberships", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "read_membership": CapabilityOperation(
                    target=self.read_membership
                    if callable(getattr(memberships, "read_membership", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "grant_membership": CapabilityOperation(
                    target=self.grant_membership
                    if callable(getattr(memberships, "grant_membership", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "suspend_membership": CapabilityOperation(
                    target=self.suspend_membership
                    if callable(getattr(memberships, "suspend_membership", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "reinstate_membership": CapabilityOperation(
                    target=self.reinstate_membership
                    if callable(getattr(memberships, "reinstate_membership", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "revoke_membership": CapabilityOperation(
                    target=self.revoke_membership
                    if callable(getattr(memberships, "revoke_membership", None))
                    else None,
                    required=False,
                    delegated=True,
                ),
                "create_workspace": CapabilityOperation(
                    target=self.create_workspace, delegated=True
                ),
                "list_workspaces": CapabilityOperation(
                    target=self.list_workspaces, delegated=True
                ),
                "read_workspace": CapabilityOperation(
                    target=self.read_workspace, delegated=True
                ),
                "update_workspace": CapabilityOperation(
                    target=self.update_workspace, delegated=True
                ),
                "retire_workspace": CapabilityOperation(
                    target=self.retire_workspace, delegated=True
                ),
            },
        )
        self.platform = IdentityScope("platform", platform_instance_id)

    async def create_workspace(self, actor_id: str, spec: AdminTenantCreate):
        await require_identity_permission(
            self.authorize, actor_id, "platform.workspaces.create", self.platform
        )
        for value in (spec.name, spec.email, spec.slug):
            identity_name(value)
        return WorkspaceIdentity.from_tenant(
            await self.repository.create_workspace(spec)
        )

    async def list_workspaces(self, actor_id: str):
        await require_identity_permission(
            self.authorize, actor_id, "platform.workspaces.list", self.platform
        )
        return [
            WorkspaceIdentity.from_tenant(tenant)
            for tenant in await self.repository.list_workspaces()
        ]

    async def read_workspace(self, actor_id: str, workspace_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        result = await self.repository.read_workspace(workspace_id)
        return WorkspaceIdentity.from_tenant(result) if result else None

    async def update_workspace(
        self, actor_id: str, workspace_id: UUID, spec: AdminTenantUpdate
    ):
        if spec.is_active is not None:
            raise ValueError(
                "use the workspace lifecycle operation to retire a workspace"
            )
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.update",
            IdentityScope("workspace", str(workspace_id)),
        )
        for value in (spec.name, spec.email, spec.slug):
            if value is not None:
                identity_name(value)
        result = await self.repository.update_workspace(workspace_id, spec)
        return WorkspaceIdentity.from_tenant(result) if result else None

    async def retire_workspace(self, actor_id: str, workspace_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.identity.retire",
            IdentityScope("workspace", str(workspace_id)),
        )
        result = await self.repository.update_workspace(
            workspace_id, AdminTenantUpdate(is_active=False)
        )
        return WorkspaceIdentity.from_tenant(result) if result else None

    async def list_memberships(
        self, actor_id: str, tenant_id: str
    ) -> tuple[TenantMembership, ...]:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.list",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.list_memberships(tenant_id)

    async def read_membership(
        self, actor_id: str, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id or not principal_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.read",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.read_membership(tenant_id, principal_id)

    async def grant_membership(
        self, actor_id: str, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id or not principal_id or actor_id == principal_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.grant",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.grant_membership(tenant_id, principal_id)

    async def suspend_membership(
        self, actor_id: str, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id or not principal_id or actor_id == principal_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.suspend",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.suspend_membership(tenant_id, principal_id)

    async def reinstate_membership(
        self, actor_id: str, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id or not principal_id or actor_id == principal_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.restore",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.reinstate_membership(tenant_id, principal_id)

    async def revoke_membership(
        self, actor_id: str, tenant_id: str, principal_id: str
    ) -> TenantMembership:
        if self.memberships is None:
            raise NotImplementedError("tenant membership operations unavailable")
        if not tenant_id or not principal_id or actor_id == principal_id:
            raise PermissionError("invalid membership scope")
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.members.remove",
            IdentityScope("workspace", tenant_id),
        )
        return await self.memberships.revoke_membership(tenant_id, principal_id)
