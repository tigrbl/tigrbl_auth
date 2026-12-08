"""Contracts for explicitly scoped administrator and workspace identities."""

from dataclasses import dataclass
from typing import Literal, Protocol
from .identity_errors import IdentityConflict as IdentityConflict


IdentityStatus = Literal["active", "suspended", "revoked"]


class PlatformAdministratorIdentityContract(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def platform_instance_id(self) -> str: ...

    @property
    def principal_id(self) -> str: ...

    @property
    def status(self) -> IdentityStatus: ...


class WorkspaceIdentityContract(Protocol):
    @property
    def workspace_id(self) -> str: ...

    @property
    def name(self) -> str: ...

    @property
    def is_active(self) -> bool: ...


@dataclass(frozen=True, slots=True)
class IdentityScope:
    """Authorization target supplied by the use case."""

    kind: Literal["platform", "workspace"]
    id: str


class IdentityAuthorizer(Protocol):
    async def __call__(
        self, actor_id: str, permission: str, scope: IdentityScope
    ) -> bool: ...


async def require_identity_permission(
    authorize: IdentityAuthorizer, actor_id: str, permission: str, scope: IdentityScope
) -> None:
    if not actor_id or await authorize(actor_id, permission, scope) is not True:
        raise PermissionError("identity operation is not permitted")


def identity_name(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 120:
        raise ValueError("a value of 1 to 120 characters is required")
    return value