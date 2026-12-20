"""Authorized agent-identity operations."""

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
    identity_name,
    require_identity_permission,
)


class AgentIdentityOperations(Protocol):
    async def register(self, workspace_id: UUID, name: str): ...
    async def list_agents(self, workspace_id: UUID): ...
    async def read_agent(self, workspace_id: UUID, agent_id: UUID): ...
    async def set_status(self, workspace_id: UUID, agent_id: UUID, status: str): ...
    async def bind_workload(
        self, workspace_id: UUID, agent_id: UUID, workload_id: UUID
    ): ...
    async def unbind_workload(
        self, workspace_id: UUID, agent_id: UUID, workload_id: UUID
    ): ...


class AgentIdentityCapability(Capability):
    def __init__(
        self, operations: AgentIdentityOperations, authorize: IdentityAuthorizer
    ) -> None:
        for method in (
            "bind_workload",
            "list_agents",
            "read_agent",
            "register",
            "set_status",
            "unbind_workload",
        ):
            if not callable(getattr(operations, method, None)):
                raise TypeError(f"missing operation {method}")
        self._bound = operations
        self.authorize = authorize
        super().__init__(
            CapabilityDefinition("identity-admin.agent-identity", "1.0"),
            operations={
                "register": CapabilityOperation(target=self.register, delegated=True),
                "list_agents": CapabilityOperation(
                    target=self.list_agents, delegated=True
                ),
                "read_agent": CapabilityOperation(
                    target=self.read_agent, delegated=True
                ),
                "suspend": CapabilityOperation(target=self.suspend, delegated=True),
                "reinstate": CapabilityOperation(target=self.reinstate, delegated=True),
                "revoke": CapabilityOperation(target=self.revoke, delegated=True),
                "bind_workload": CapabilityOperation(
                    target=self.bind_workload, delegated=True
                ),
                "unbind_workload": CapabilityOperation(
                    target=self.unbind_workload, delegated=True
                ),
            },
        )

    async def register(self, actor_id: str, workspace_id: UUID, name: str):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.register",
            IdentityScope("workspace", str(workspace_id)),
        )
        name = identity_name(name)
        return await self._bound.register(workspace_id, name)

    async def list_agents(self, actor_id: str, workspace_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.list_agents(workspace_id)

    async def read_agent(self, actor_id: str, workspace_id: UUID, agent_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.read",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.read_agent(workspace_id, agent_id)

    async def suspend(self, actor_id: str, workspace_id: UUID, agent_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.suspend",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_status(workspace_id, agent_id, "suspended")

    async def reinstate(self, actor_id: str, workspace_id: UUID, agent_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.reinstate",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_status(workspace_id, agent_id, "active")

    async def revoke(self, actor_id: str, workspace_id: UUID, agent_id: UUID):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.revoke",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.set_status(workspace_id, agent_id, "revoked")

    async def bind_workload(
        self, actor_id: str, workspace_id: UUID, agent_id: UUID, workload_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.bind",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.bind_workload(workspace_id, agent_id, workload_id)

    async def unbind_workload(
        self, actor_id: str, workspace_id: UUID, agent_id: UUID, workload_id: UUID
    ):
        await require_identity_permission(
            self.authorize,
            actor_id,
            "workspace.agents.bind",
            IdentityScope("workspace", str(workspace_id)),
        )
        return await self._bound.unbind_workload(workspace_id, agent_id, workload_id)
