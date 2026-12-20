"""Tenant membership administration shared with the workspace compatibility API."""

from tba_contracts_identity.capabilities import CapabilityOperation
from tba_contracts_identity.principals import TenantMembership
from tba_contracts_identity.principals.memberships import MembershipOperations
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
    require_identity_permission,
)


class MembershipAdministration:
    memberships: MembershipOperations | None
    authorize: IdentityAuthorizer | None

    def membership_operations(self):
        if self.memberships is not None and not callable(self.authorize):
            raise TypeError("membership authorization required")
        return {
            name: CapabilityOperation(
                target=getattr(self, name)
                if callable(getattr(self.memberships, name, None))
                else None,
                required=False,
                delegated=True,
            )
            for name in (
                "list_memberships",
                "read_membership",
                "grant_membership",
                "suspend_membership",
                "reinstate_membership",
                "revoke_membership",
            )
        }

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
