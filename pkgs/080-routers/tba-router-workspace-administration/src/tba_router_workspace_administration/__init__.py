"""Mountable Tigrbl routes for workspace-administration."""

from uuid import UUID

from tigrbl import Request, TigrblRouter
from tba_contracts_identity.admin_tenants import AdminTenantCreate, AdminTenantUpdate
from tba_router_administration_gate.scoped_identity import (
    IdentityActorResolver, IdentityRequestBody, identity_body, identity_id, invoke_identity,
)
from tba_capability_workspace_administration import WorkspaceAdministrationCapability


class CreateWorkspace(IdentityRequestBody):
    name: str
    slug: str
    email: str
    realm_id: str | None = None


class UpdateWorkspace(IdentityRequestBody):
    name: str | None = None
    slug: str | None = None
    email: str | None = None
    realm_id: str | None = None


def build_workspace_administration_router(
    capability: WorkspaceAdministrationCapability, resolve_actor: IdentityActorResolver
) -> TigrblRouter:
    router = TigrblRouter()

    @router.route("/workspaces", methods=["POST"])
    async def workspace_administration_create_workspace(request: Request):
        body = await identity_body(request, CreateWorkspace)
        return await invoke_identity(
            request, resolve_actor, capability.create_workspace, AdminTenantCreate(**body.model_dump())
        )

    @router.route("/workspaces", methods=["GET"])
    async def workspace_administration_list_workspaces(request: Request):
        return await invoke_identity(
            request, resolve_actor, capability.list_workspaces
        )

    @router.route("/workspaces/{workspace_id}", methods=["GET"])
    async def workspace_administration_read_workspace(request: Request, workspace_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.read_workspace, identity_id(workspace_id)
        )

    @router.route("/workspaces/{workspace_id}", methods=["PATCH"])
    async def workspace_administration_update_workspace(request: Request, workspace_id: str):
        body = await identity_body(request, UpdateWorkspace)
        return await invoke_identity(
            request, resolve_actor, capability.update_workspace, identity_id(workspace_id), AdminTenantUpdate(**body.model_dump())
        )

    @router.route("/workspaces/{workspace_id}/retire", methods=["POST"])
    async def workspace_administration_retire_workspace(request: Request, workspace_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.retire_workspace, identity_id(workspace_id)
        )

    return router
