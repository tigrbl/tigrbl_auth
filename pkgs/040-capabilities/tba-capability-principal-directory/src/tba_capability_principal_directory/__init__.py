"""Authorized principal-directory operations."""

from typing import Protocol
from uuid import UUID

from tba_concrete_capability import Capability
from tba_contracts_identity.capabilities import (
    CapabilityDefinition,
    CapabilityOperation,
)
from tba_contracts_identity.principals import PrincipalKind
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
    identity_name,
    require_identity_permission,
)


class PrincipalDirectoryOperations(Protocol):
    async def create_directory(
        self, workspace_id: UUID, name: str, allowed_principal_kinds: tuple[str, ...]
    ): ...
    async def list_directories(self, workspace_id: UUID): ...
    async def read_directory(self, workspace_id: UUID, directory_id: UUID): ...
    async def rename_directory(
        self, workspace_id: UUID, directory_id: UUID, name: str
    ): ...
    async def archive_directory(self, workspace_id: UUID, directory_id: UUID): ...
    async def enroll(
        self,
        workspace_id: UUID,
        directory_id: UUID,
        principal_id: UUID,
        enrolled_by: str,
    ): ...
    async def list_memberships(self, workspace_id: UUID, directory_id: UUID): ...
    async def read_membership(
        self, workspace_id: UUID, directory_id: UUID, membership_id: UUID
    ): ...
    async def set_membership_status(
        self, workspace_id: UUID, directory_id: UUID, membership_id: UUID, status: str
    ): ...
    async def bind_client(
        self, workspace_id: UUID, directory_id: UUID, client_id: UUID
    ): ...
    async def unbind_client(
        self, workspace_id: UUID, directory_id: UUID, client_id: UUID
    ): ...


class PrincipalDirectoryCapability(Capability):
    def __init__(
        self, operations: PrincipalDirectoryOperations, authorize: IdentityAuthorizer
    ) -> None:
        for method in (
            "archive_directory",
            "bind_client",
            "create_directory",
            "enroll",
            "list_directories",
            "list_memberships",
            "read_directory",
            "read_membership",
            "rename_directory",
            "set_membership_status",
            "unbind_client",
        ):
            if not callable(getattr(operations, method, None)):
                raise TypeError(f"missing operation {method}")
        self._bound = operations
        self.authorize = authorize
        super().__init__(
            CapabilityDefinition("identity-admin.principal-directory", "1.0"),
            operations={
                "create_directory": CapabilityOperation(
                    target=self.create_directory, delegated=True
                ),
                "list_directories": CapabilityOperation(
                    target=self.list_directories, delegated=True
                ),
                "read_directory": CapabilityOperation(
                    target=self.read_directory, delegated=True
                ),
                "rename_directory": CapabilityOperation(
                    target=self.rename_directory, delegated=True
                ),
                "archive_directory": CapabilityOperation(
                    target=self.archive_directory, delegated=True
                ),
                "enroll": CapabilityOperation(target=self.enroll, delegated=True),
                "list_memberships": CapabilityOperation(
                    target=self.list_memberships, delegated=True
                ),
                "read_membership": CapabilityOperation(
                    target=self.read_membership, delegated=True
                ),
                "suspend_membership": CapabilityOperation(
                    target=self.suspend_membership, delegated=True
                ),
                "reinstate_membership": CapabilityOperation(
                    target=self.reinstate_membership, delegated=True
                ),
                "revoke_membership": CapabilityOperation(
                    target=self.revoke_membership, delegated=True
                ),
                "bind_client": CapabilityOperation(
                    target=self.bind_client, delegated=True
                ),
                "unbind_client": CapabilityOperation(
                    target=self.unbind_client, delegated=True
                ),
            },
        )

    async def create_directory(
        self,
        actor_id: str,
        workspace_id: UUID,
        name: str,
        allowed_principal_kinds: tuple[str, ...],
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.create",
            IdentityScope("workspace", str(workspace_id)),
        )
        name = identity_name(name)
        if not allowed_principal_kinds:
            raise ValueError("at least one allowed principal kind is required")
        allowed_principal_kinds = tuple(
            dict.fromkeys(PrincipalKind(kind).value for kind in allowed_principal_kinds)
        )
        return await self._bound.create_directory(
            workspace_id, name, allowed_principal_kinds
        )

    async def list_directories(self, actor_id: str, workspace_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.list_directories(workspace_id)

    async def read_directory(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.read_directory(workspace_id, directory_id)

    async def rename_directory(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, name: str
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.update",
            IdentityScope("workspace", str(workspace_id)),
        )
        name = identity_name(name)
        return await self._bound.rename_directory(workspace_id, directory_id, name)

    async def archive_directory(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.archive",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.archive_directory(workspace_id, directory_id)

    async def enroll(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, principal_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.enroll",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.enroll(
            workspace_id, directory_id, principal_id, actor_id
        )

    async def list_memberships(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.list_memberships(workspace_id, directory_id)

    async def read_membership(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, membership_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.read_membership(
            workspace_id, directory_id, membership_id
        )

    async def suspend_membership(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, membership_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.suspend",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_membership_status(
            workspace_id, directory_id, membership_id, "suspended"
        )

    async def reinstate_membership(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, membership_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.reinstate",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_membership_status(
            workspace_id, directory_id, membership_id, "active"
        )

    async def revoke_membership(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, membership_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.members.revoke",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_membership_status(
            workspace_id, directory_id, membership_id, "revoked"
        )

    async def bind_client(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, client_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.clients.bind",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.bind_client(workspace_id, directory_id, client_id)

    async def unbind_client(
        self, actor_id: str, workspace_id: UUID, directory_id: UUID, client_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.directories.clients.bind",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.unbind_client(workspace_id, directory_id, client_id)
