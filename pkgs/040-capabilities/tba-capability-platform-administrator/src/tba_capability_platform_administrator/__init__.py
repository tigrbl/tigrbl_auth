"""Authorized platform-administrator operations."""

from typing import Protocol
from uuid import UUID

from tba_concrete_capability import Capability
from tba_contracts_identity.capabilities import (
    CapabilityDefinition,
    CapabilityOperation,
)
from tba_contracts_identity.scoped_identities import (
    IdentityAuthorizer,
    IdentityScope,
    require_identity_permission,
)


class PlatformAdministratorOperations(Protocol):
    async def enroll(self, platform_instance_id: str, principal_id: UUID): ...
    async def list_administrators(self, platform_instance_id: str): ...
    async def read_administrator(
        self, platform_instance_id: str, administrator_id: UUID
    ): ...
    async def set_status(
        self, platform_instance_id: str, administrator_id: UUID, status: str
    ): ...


class PlatformAdministratorCapability(Capability):
    def __init__(
        self, operations: PlatformAdministratorOperations, authorize: IdentityAuthorizer
    ) -> None:
        for method in (
            "enroll",
            "list_administrators",
            "read_administrator",
            "set_status",
        ):
            if not callable(getattr(operations, method, None)):
                raise TypeError(f"missing operation {method}")
        self._bound = operations
        self.authorize = authorize
        super().__init__(
            CapabilityDefinition("identity-admin.platform-administrator", "1.0"),
            operations={
                "enroll": CapabilityOperation(target=self.enroll, delegated=True),
                "list_administrators": CapabilityOperation(
                    target=self.list_administrators, delegated=True
                ),
                "read_administrator": CapabilityOperation(
                    target=self.read_administrator, delegated=True
                ),
                "suspend": CapabilityOperation(target=self.suspend, delegated=True),
                "reinstate": CapabilityOperation(target=self.reinstate, delegated=True),
                "revoke": CapabilityOperation(target=self.revoke, delegated=True),
            },
        )

    async def enroll(
        self, actor_id: str, platform_instance_id: str, principal_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.enroll",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.enroll(platform_instance_id, principal_id)

    async def list_administrators(self, actor_id: str, platform_instance_id: str):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.read",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.list_administrators(platform_instance_id)

    async def read_administrator(
        self, actor_id: str, platform_instance_id: str, administrator_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.read",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.read_administrator(
            platform_instance_id, administrator_id
        )

    async def suspend(
        self, actor_id: str, platform_instance_id: str, administrator_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.suspend",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.set_status(
            platform_instance_id, administrator_id, "suspended"
        )

    async def reinstate(
        self, actor_id: str, platform_instance_id: str, administrator_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.reinstate",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.set_status(
            platform_instance_id, administrator_id, "active"
        )

    async def revoke(
        self, actor_id: str, platform_instance_id: str, administrator_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "platform.administrators.revoke",
            IdentityScope("platform", str(platform_instance_id)),
        )
        return await self._bound.set_status(
            platform_instance_id, administrator_id, "revoked"
        )
