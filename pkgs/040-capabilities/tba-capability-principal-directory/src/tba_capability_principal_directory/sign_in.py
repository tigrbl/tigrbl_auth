"""OAuth authorization policy for clients that require directory membership."""

from collections.abc import Awaitable, Callable, Collection
from uuid import UUID

from tba_durability_principal_directory import PrincipalDirectoryRepository


PrincipalResolver = Callable[[UUID, UUID], Awaitable[UUID | None]]


class DirectorySignInPolicy:
    def __init__(
        self,
        repository: PrincipalDirectoryRepository,
        resolve_principal: PrincipalResolver,
        *,
        restricted_clients: Collection[UUID],
    ) -> None:
        self.repository = repository
        self.resolve_principal = resolve_principal
        self.restricted_clients = frozenset(restricted_clients)

    async def allows(self, client_id: UUID, workspace_id: UUID | None, user_id: UUID) -> bool:
        if client_id not in self.restricted_clients:
            return True
        if workspace_id is None:
            return False
        principal_id = await self.resolve_principal(workspace_id, user_id)
        if principal_id is None:
            return False
        return await self.repository.is_client_eligible(workspace_id, client_id, principal_id)
