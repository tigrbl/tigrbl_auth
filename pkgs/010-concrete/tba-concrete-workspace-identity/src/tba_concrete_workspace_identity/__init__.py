"""Concrete identity records."""

from dataclasses import dataclass

from tba_contracts_identity.admin_tenants import AdminTenant


@dataclass(frozen=True, slots=True)
class WorkspaceIdentity:
    workspace_id: str
    name: str
    slug: str
    email: str
    realm_id: str | None
    is_active: bool

    @classmethod
    def from_tenant(cls, tenant: AdminTenant) -> "WorkspaceIdentity":
        return cls(
            workspace_id=tenant.tenant_id,
            name=tenant.name,
            slug=tenant.slug,
            email=tenant.email,
            realm_id=tenant.realm_id,
            is_active=tenant.is_active,
        )
