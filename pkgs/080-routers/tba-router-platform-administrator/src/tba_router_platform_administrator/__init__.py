"""Mountable Tigrbl routes for platform-administrator."""

from uuid import UUID

from tigrbl import Request, TigrblRouter
from tba_router_administration_gate.scoped_identity import (
    IdentityActorResolver, IdentityRequestBody, identity_body, identity_id, invoke_identity,
)
from tba_capability_platform_administrator import PlatformAdministratorCapability


class Enroll(IdentityRequestBody):
    principal_id: UUID


def build_platform_administrator_router(
    capability: PlatformAdministratorCapability, resolve_actor: IdentityActorResolver
) -> TigrblRouter:
    router = TigrblRouter()

    @router.route("/platforms/{platform_instance_id}/administrators", methods=["POST"])
    async def platform_administrator_enroll(request: Request, platform_instance_id: str):
        body = await identity_body(request, Enroll)
        return await invoke_identity(
            request, resolve_actor, capability.enroll, platform_instance_id, body.principal_id
        )

    @router.route("/platforms/{platform_instance_id}/administrators", methods=["GET"])
    async def platform_administrator_list_administrators(request: Request, platform_instance_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.list_administrators, platform_instance_id
        )

    @router.route("/platforms/{platform_instance_id}/administrators/{administrator_id}", methods=["GET"])
    async def platform_administrator_read_administrator(request: Request, platform_instance_id: str, administrator_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.read_administrator, platform_instance_id, identity_id(administrator_id)
        )

    @router.route("/platforms/{platform_instance_id}/administrators/{administrator_id}/suspend", methods=["POST"])
    async def platform_administrator_suspend(request: Request, platform_instance_id: str, administrator_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.suspend, platform_instance_id, identity_id(administrator_id)
        )

    @router.route("/platforms/{platform_instance_id}/administrators/{administrator_id}/reinstate", methods=["POST"])
    async def platform_administrator_reinstate(request: Request, platform_instance_id: str, administrator_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.reinstate, platform_instance_id, identity_id(administrator_id)
        )

    @router.route("/platforms/{platform_instance_id}/administrators/{administrator_id}/revoke", methods=["POST"])
    async def platform_administrator_revoke(request: Request, platform_instance_id: str, administrator_id: str):
        return await invoke_identity(
            request, resolve_actor, capability.revoke, platform_instance_id, identity_id(administrator_id)
        )

    return router
