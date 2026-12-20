"""OAuth authorization policy for clients that require directory membership."""

from collections.abc import Awaitable, Callable, Collection
from typing import Protocol
from uuid import UUID


class PrincipalDirectoryOperations(Protocol):
    async def is_client_eligible(
        self, workspace_id: UUID, client_id: UUID, principal_id: UUID
    ): ...


PrincipalResolver = Callable[[UUID, UUID], Awaitable[UUID | None]]


class DirectorySignInPolicy:
    def __init__(
        self,
        operations: PrincipalDirectoryOperations,
        resolve_principal: PrincipalResolver,
        *,
        restricted_clients: Collection[UUID],
    ) -> None:
        for method in ("is_client_eligible",):
            if not callable(getattr(operations, method, None)):
                raise TypeError(f"missing operation {method}")
        self._bound = operations
        self.resolve_principal = resolve_principal
        self.restricted_clients = frozenset(restricted_clients)

    async def allows(
        self, client_id: UUID, workspace_id: UUID | None, user_id: UUID
    ) -> bool:
        if client_id not in self.restricted_clients:
            return True
        if workspace_id is None:
            return False
        principal_id = await self.resolve_principal(workspace_id, user_id)
        if principal_id is None:
            return False
        return await self._bound.is_client_eligible(
            workspace_id, client_id, principal_id
        )
