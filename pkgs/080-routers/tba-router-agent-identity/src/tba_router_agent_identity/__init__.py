"""Mountable Tigrbl routes for agent-identity."""

from uuid import UUID

from tigrbl import Request, TigrblRouter
from tba_router_administration_gate.scoped_identity import (
    IdentityActorResolver, IdentityRequestBody, identity_body, identity_id, invoke_identity,
)
from tba_capability_agent_identity import AgentIdentityCapability


class Register(IdentityRequestBody):
    name: str


def build_agent_identity_router(
    capability: AgentIdentityCapability, resolve_actor: IdentityActorResolver
) -> TigrblRouter:
    router = TigrblRouter()

    @router.route("/workspaces/{workspace_id}/agents", methods=["POST"])
    async def agent_identity_register(request: Request, workspace_id: str):
        body = await identity_body(request, Register)
        return await invoke_identity(
            request, resolve_actor, capability.register, identity_id(workspace_id), body.name
        )

    @router.route("/workspaces/{workspace_id}/agents", methods=["GET"])
    async def agent_identity_list_agents(request: Request, workspace_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.list_agents, identity_id(workspace_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}", methods=["GET"])
    async def agent_identity_read_agent(request: Request, workspace_id: str, agent_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.read_agent, identity_id(workspace_id), identity_id(agent_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}/suspend", methods=["POST"])
    async def agent_identity_suspend(request: Request, workspace_id: str, agent_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.suspend, identity_id(workspace_id), identity_id(agent_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}/reinstate", methods=["POST"])
    async def agent_identity_reinstate(request: Request, workspace_id: str, agent_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.reinstate, identity_id(workspace_id), identity_id(agent_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}/revoke", methods=["POST"])
    async def agent_identity_revoke(request: Request, workspace_id: str, agent_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.revoke, identity_id(workspace_id), identity_id(agent_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}/workloads/{workload_id}", methods=["PUT"])
    async def agent_identity_bind_workload(request: Request, workspace_id: str, agent_id: str, workload_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.bind_workload, identity_id(workspace_id), identity_id(agent_id), identity_id(workload_id)
        )

    @router.route("/workspaces/{workspace_id}/agents/{agent_id}/workloads/{workload_id}", methods=["DELETE"])
    async def agent_identity_unbind_workload(request: Request, workspace_id: str, agent_id: str, workload_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.unbind_workload, identity_id(workspace_id), identity_id(agent_id), identity_id(workload_id)
        )

    return router
