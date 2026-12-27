"""Shared HTTP concerns for the My Account API product."""

from __future__ import annotations

import inspect
from typing import Any

from pydantic import BaseModel
from tigrbl.requests import Request
from tigrbl.runtime.status import HTTPException
from tigrbl.security import Depends
from tba_contracts_identity.account_self_service import AccountPrincipal
from tba_server_identity.account_self_service import (
    current_account_principal,
    get_db,
)


class MyAccountMutationOut(BaseModel):
    status: str
    id: str | None = None


MY_ACCOUNT_READ_SCOPE = "account:read"
MY_ACCOUNT_WRITE_SCOPE = "account:write"


def _required_token_scopes(request: Request) -> frozenset[str]:
    request_scope = getattr(request, "scope", {})
    scoped_method = (
        request_scope.get("method") if isinstance(request_scope, dict) else None
    )
    method = str(getattr(request, "method", None) or scoped_method or "").upper()
    if method in {"GET", "HEAD"}:
        return frozenset({MY_ACCOUNT_READ_SCOPE})
    if method in {"POST", "PUT", "PATCH", "DELETE"}:
        return frozenset({MY_ACCOUNT_WRITE_SCOPE})
    raise HTTPException(403, "account endpoint scope policy missing")


async def current_principal_dependency(
    request: Request,
    authorization: str | None = None,
    api_key: str | None = None,
    dpop: str | None = None,
    db: Any = Depends(get_db),
) -> AccountPrincipal:
    app_state = getattr(getattr(request, "app", None), "state", None)
    provider = getattr(app_state, "tba_auth_account_principal_provider", None)
    if callable(provider):
        provided = provider(request)
        principal = await provided if inspect.isawaitable(provided) else provided
        if not isinstance(principal, AccountPrincipal):
            raise TypeError("account principal provider returned an invalid principal")
        return principal
    headers = getattr(request, "headers", {})
    authorization = (
        authorization
        or headers.get("Authorization", "")
        or headers.get("authorization", "")
    )
    api_key = api_key or headers.get("x-api-key")
    dpop = dpop or headers.get("DPoP") or headers.get("dpop")
    return await current_account_principal(
        request,
        authorization=authorization,
        api_key=api_key,
        dpop=dpop,
        required_scopes=_required_token_scopes(request),
        db=db,
    )


__all__ = [
    "MY_ACCOUNT_READ_SCOPE",
    "MY_ACCOUNT_WRITE_SCOPE",
    "MyAccountMutationOut",
    "current_principal_dependency",
]
