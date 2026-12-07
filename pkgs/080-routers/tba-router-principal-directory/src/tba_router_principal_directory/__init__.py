"""Mountable Tigrbl routes for principal-directory."""

from uuid import UUID

from tigrbl import Request, TigrblRouter
from tba_router_administration_gate.scoped_identity import (
    IdentityActorResolver, IdentityRequestBody, identity_body, identity_id, invoke_identity,
)
from tba_capability_principal_directory import PrincipalDirectoryCapability


class CreateDirectory(IdentityRequestBody):
    name: str
    allowed_principal_kinds: tuple[str, ...] = ("user",)


class RenameDirectory(IdentityRequestBody):
    name: str


class Enroll(IdentityRequestBody):
    principal_id: UUID


def build_principal_directory_router(
    capability: PrincipalDirectoryCapability, resolve_actor: IdentityActorResolver
) -> TigrblRouter:
    router = TigrblRouter()

    @router.route("/workspaces/{workspace_id}/directories", methods=["POST"])
    async def principal_directory_create_directory(request: Request, workspace_id: str):
        body = await identity_body(request, CreateDirectory)
        return await invoke_identity(
            request, resolve_actor, capability.create_directory, identity_id(workspace_id), body.name, body.allowed_principal_kinds
        )

    @router.route("/workspaces/{workspace_id}/directories", methods=["GET"])
    async def principal_directory_list_directories(request: Request, workspace_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.list_directories, identity_id(workspace_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}", methods=["GET"])
    async def principal_directory_read_directory(request: Request, workspace_id: str, directory_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.read_directory, identity_id(workspace_id), identity_id(directory_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}", methods=["PATCH"])
    async def principal_directory_rename_directory(request: Request, workspace_id: str, directory_id: str):
        body = await identity_body(request, RenameDirectory)
        return await invoke_identity(
            request, resolve_actor, capability.rename_directory, identity_id(workspace_id), identity_id(directory_id), body.name
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/archive", methods=["POST"])
    async def principal_directory_archive_directory(request: Request, workspace_id: str, directory_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.archive_directory, identity_id(workspace_id), identity_id(directory_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships", methods=["POST"])
    async def principal_directory_enroll(request: Request, workspace_id: str, directory_id: str):
        body = await identity_body(request, Enroll)
        return await invoke_identity(
            request, resolve_actor, capability.enroll, identity_id(workspace_id), identity_id(directory_id), body.principal_id
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships", methods=["GET"])
    async def principal_directory_list_memberships(request: Request, workspace_id: str, directory_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.list_memberships, identity_id(workspace_id), identity_id(directory_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships/{membership_id}", methods=["GET"])
    async def principal_directory_read_membership(request: Request, workspace_id: str, directory_id: str, membership_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.read_membership, identity_id(workspace_id), identity_id(directory_id), identity_id(membership_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships/{membership_id}/suspend", methods=["POST"])
    async def principal_directory_suspend_membership(request: Request, workspace_id: str, directory_id: str, membership_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.suspend_membership, identity_id(workspace_id), identity_id(directory_id), identity_id(membership_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships/{membership_id}/reinstate", methods=["POST"])
    async def principal_directory_reinstate_membership(request: Request, workspace_id: str, directory_id: str, membership_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.reinstate_membership, identity_id(workspace_id), identity_id(directory_id), identity_id(membership_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/memberships/{membership_id}/revoke", methods=["POST"])
    async def principal_directory_revoke_membership(request: Request, workspace_id: str, directory_id: str, membership_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.revoke_membership, identity_id(workspace_id), identity_id(directory_id), identity_id(membership_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/clients/{client_id}", methods=["PUT"])
    async def principal_directory_bind_client(request: Request, workspace_id: str, directory_id: str, client_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.bind_client, identity_id(workspace_id), identity_id(directory_id), identity_id(client_id)
        )

    @router.route("/workspaces/{workspace_id}/directories/{directory_id}/clients/{client_id}", methods=["DELETE"])
    async def principal_directory_unbind_client(request: Request, workspace_id: str, directory_id: str, client_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.unbind_client, identity_id(workspace_id), identity_id(directory_id), identity_id(client_id)
        )

    return router
