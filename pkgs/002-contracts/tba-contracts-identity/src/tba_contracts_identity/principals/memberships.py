from typing import Protocol
from .models import TenantMembership


class MembershipOperations(Protocol):
    async def list_memberships(
        self, tenant_id: str
    ) -> tuple[TenantMembership, ...]: ...
    async def read_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership: ...
    async def grant_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership: ...
    async def suspend_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership: ...
    async def reinstate_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership: ...
    async def revoke_membership(
        self, tenant_id: str, principal_id: str
    ) -> TenantMembership: ...
