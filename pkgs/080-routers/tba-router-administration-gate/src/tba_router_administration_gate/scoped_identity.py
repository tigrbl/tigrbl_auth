"""HTTP adaptation for scoped identity administration."""

from collections.abc import Awaitable, Callable
from dataclasses import asdict, is_dataclass

from pydantic import BaseModel, ConfigDict
from uuid import UUID

from tigrbl import JSONResponse, Request
from tigrbl.runtime.status import HTTPException

from tba_contracts_identity.scoped_identities import IdentityConflict


IdentityActorResolver = Callable[[Request], Awaitable[str | None]]


class IdentityRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


async def identity_body(request: Request, model: type[IdentityRequestBody]):
    try:
        return model.model_validate(await request.json())
    except ValueError as exc:
        raise HTTPException(400, "invalid identity request") from exc


def identity_id(value: str | UUID) -> UUID:
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise HTTPException(400, "invalid identity identifier") from exc


async def invoke_identity(request, resolve_actor, operation, *args):
    actor_id = await resolve_actor(request)
    if not actor_id:
        raise HTTPException(401, "authentication required")
    try:
        result = await operation(actor_id, *args)
    except PermissionError as exc:
        raise HTTPException(403, "identity operation forbidden") from exc
    except IdentityConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if result is None or result is False:
        raise HTTPException(404, "identity record not found")
    if isinstance(result, list):
        return JSONResponse([asdict(item) for item in result])
    if is_dataclass(result):
        return JSONResponse(asdict(result))
    return JSONResponse({"ok": True})
