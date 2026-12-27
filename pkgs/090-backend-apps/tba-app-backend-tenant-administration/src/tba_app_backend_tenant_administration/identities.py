"""Tenant-scoped identity-administration HTTP routes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, constr
from tigrbl import TigrblRouter
from tigrbl.requests import Request
from tigrbl.runtime.status import HTTPException
from tigrbl.security import Depends
from tba_contracts_identity.admin_identities import (
    AdminIdentity,
    AdminIdentityCreate,
    AdminIdentityUpdate,
    IdentityAdministrationConflictError,
    IdentityAdministrationNotFoundError,
    IdentityAdministrationPolicyError,
    IdentityAdministrationValidationError,
)
from tba_contracts_identity.admin_tenants import (
    PlatformAdministrator,
    TenantAdministratorAuthenticationError,
)
from tba_router_administration_gate import ADMIN_OPENAPI_SECURITY_DEPENDENCIES
from tba_server_identity.platform_identity_administration import (
    get_db,
    identity_administration_for_request,
    require_identity_administrator,
)


_email = constr(strip_whitespace=True, min_length=3, max_length=120)
_password = constr(min_length=8, max_length=256)
_username = constr(strip_whitespace=True, min_length=3, max_length=80)
_ActorArguments = Callable[[PlatformAdministrator], tuple[object, ...]]


class TenantAdminIdentityOut(BaseModel):
    id: str
    tenant_id: str
    username: str
    email: str
    is_active: bool = True
    is_admin: bool = False
    is_superuser: bool = False
    must_change_password: bool = False
    roles: list[str] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


class TenantAdminIdentityProvisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: _username
    email: _email
    password: _password
    must_change_password: bool = True


class TenantAdminIdentityUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: _username | None = None
    email: _email | None = None
    password: _password | None = None
    is_active: bool | None = None
    must_change_password: bool | None = None


def _identity_payload(row: AdminIdentity) -> TenantAdminIdentityOut:
    return TenantAdminIdentityOut(
        id=row.identity_id,
        tenant_id=row.tenant_id,
        username=row.username,
        email=row.email,
        is_active=row.is_active,
        is_admin=row.is_admin,
        is_superuser=row.is_superuser,
        must_change_password=row.must_change_password,
        roles=list(row.roles),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _invoke(
    request: Request,
    db: Any,
    operation: str,
    arguments: _ActorArguments,
) -> object:
    try:
        actor = await require_identity_administrator(request, db)
        capability = identity_administration_for_request(request, db)
        return (await capability.call(operation, actor, *arguments(actor))).value
    except TenantAdministratorAuthenticationError as exc:
        raise HTTPException(401, str(exc)) from exc
    except IdentityAdministrationPolicyError as exc:
        raise HTTPException(403, str(exc)) from exc
    except IdentityAdministrationNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except IdentityAdministrationConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except IdentityAdministrationValidationError as exc:
        raise HTTPException(400, str(exc)) from exc


router = TigrblRouter()


@router.route(
    "/admin/identities",
    methods=["GET"],
    response_model=list[TenantAdminIdentityOut],
    dependencies=list(ADMIN_OPENAPI_SECURITY_DEPENDENCIES),
)
async def tenant_list_identities(
    request: Request,
    db: Any = Depends(get_db),
) -> list[TenantAdminIdentityOut]:
    rows = await _invoke(
        request,
        db,
        "list_identities",
        lambda actor: (actor.tenant_id,),
    )
    return [_identity_payload(row) for row in rows]


@router.route(
    "/admin/identities",
    methods=["POST"],
    response_model=TenantAdminIdentityOut,
    dependencies=list(ADMIN_OPENAPI_SECURITY_DEPENDENCIES),
)
async def tenant_create_identity(
    request: Request,
    payload: TenantAdminIdentityProvisionIn | None = None,
    db: Any = Depends(get_db),
) -> TenantAdminIdentityOut:
    if payload is None:
        payload = TenantAdminIdentityProvisionIn.model_validate(
            await request.json() or {}
        )
    row = await _invoke(
        request,
        db,
        "create_identity",
        lambda actor: (
            AdminIdentityCreate(
                tenant_id=actor.tenant_id,
                username=payload.username,
                email=str(payload.email),
                password=payload.password,
                must_change_password=payload.must_change_password,
            ),
        ),
    )
    return _identity_payload(row)


@router.route(
    "/admin/identities/{user_id}",
    methods=["PATCH"],
    response_model=TenantAdminIdentityOut,
    dependencies=list(ADMIN_OPENAPI_SECURITY_DEPENDENCIES),
)
async def tenant_update_identity(
    request: Request,
    user_id: str,
    payload: TenantAdminIdentityUpdateIn | None = None,
    db: Any = Depends(get_db),
) -> TenantAdminIdentityOut:
    if payload is None:
        payload = TenantAdminIdentityUpdateIn.model_validate(
            await request.json() or {}
        )
    row = await _invoke(
        request,
        db,
        "update_identity",
        lambda _actor: (
            user_id,
            AdminIdentityUpdate(
                username=payload.username,
                email=str(payload.email) if payload.email is not None else None,
                password=payload.password,
                is_active=payload.is_active,
                must_change_password=payload.must_change_password,
            ),
        ),
    )
    return _identity_payload(row)


@router.route(
    "/admin/identities/{user_id}",
    methods=["DELETE"],
    response_model=TenantAdminIdentityOut,
    dependencies=list(ADMIN_OPENAPI_SECURITY_DEPENDENCIES),
)
async def tenant_delete_identity(
    request: Request,
    user_id: str,
    db: Any = Depends(get_db),
) -> TenantAdminIdentityOut:
    row = await _invoke(
        request,
        db,
        "delete_identity",
        lambda _actor: (user_id,),
    )
    return _identity_payload(row)


__all__ = [
    "TenantAdminIdentityOut",
    "TenantAdminIdentityProvisionIn",
    "TenantAdminIdentityUpdateIn",
    "router",
    "tenant_create_identity",
    "tenant_delete_identity",
    "tenant_list_identities",
    "tenant_update_identity",
]
