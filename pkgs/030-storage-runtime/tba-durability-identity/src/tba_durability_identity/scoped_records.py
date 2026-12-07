"""Database operations shared by scoped identity repositories."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tba_contracts_identity.scoped_identities import IdentityConflict


LIFECYCLE = {
    "active": ("suspended", "active"),
    "suspended": ("active", "suspended"),
    "revoked": ("active", "suspended", "revoked"),
    "archived": ("active", "archived"),
}


class ScopedRecords:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions

    @staticmethod
    def predicates(table, filters: Mapping[str, Any]) -> Sequence:
        return tuple(table.c[key] == value for key, value in filters.items())

    async def get(self, table, **filters):
        async with self.sessions() as session:
            statement = select(table).where(*self.predicates(table, filters))
            return (await session.execute(statement)).mappings().one_or_none()

    async def list(self, table, **filters):
        async with self.sessions() as session:
            statement = select(table).where(*self.predicates(table, filters)).order_by(table.c.id)
            return (await session.execute(statement)).mappings().all()

    @staticmethod
    async def lock_record(session, table, **filters):
        statement = select(table).where(*ScopedRecords.predicates(table, filters)).with_for_update()
        return (await session.execute(statement)).mappings().one_or_none()

    @staticmethod
    async def insert_record(session, table, **values):
        statement = insert(table).values(id=uuid4(), **values).returning(*table.c)
        return (await session.execute(statement)).mappings().one()

    async def create(self, table, validate: Callable, **values):
        try:
            async with self.sessions.begin() as session:
                await validate(session, values)
                return await self.insert_record(session, table, **values)
        except IntegrityError as exc:
            raise IdentityConflict("identity or binding already exists or references an invalid record") from exc

    async def patch(self, table, filters, **values):
        async with self.sessions.begin() as session:
            statement = update(table).where(*self.predicates(table, filters))
            result = await session.execute(statement.values(**values).returning(*table.c))
            return result.mappings().one_or_none()

    async def transition(self, table, scope: Mapping[str, Any], record_id: UUID, status: str):
        async with self.sessions.begin() as session:
            filters = {**scope, "id": record_id}
            statement = (
                update(table)
                .where(*self.predicates(table, filters), table.c.status.in_(LIFECYCLE[status]))
                .values(status=status)
                .returning(*table.c)
            )
            row = (await session.execute(statement)).mappings().one_or_none()
            if row is not None:
                return row
            exists = select(table.c.id).where(*self.predicates(table, filters))
            if await session.scalar(exists) is not None:
                raise IdentityConflict("invalid identity lifecycle transition")
            return None

    async def unbind(self, table, **filters) -> bool:
        async with self.sessions.begin() as session:
            result = await session.execute(delete(table).where(*self.predicates(table, filters)))
            return bool(result.rowcount)
