"""SQL primitives for scoped operations on the current transaction."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from tba_contracts_identity.scoped_identities import IdentityConflict

LIFECYCLE = {
    "active": ("suspended", "active"),
    "suspended": ("active", "suspended"),
    "revoked": ("active", "suspended", "revoked"),
    "archived": ("active", "archived"),
}


def predicates(table, filters: Mapping[str, Any]) -> Sequence:
    return tuple(table.c[key] == value for key, value in filters.items())


async def get(session, table, **filters):
    statement = select(table).where(*predicates(table, filters))
    return (await session.execute(statement)).mappings().one_or_none()


async def list_rows(session, table, **filters):
    statement = select(table).where(*predicates(table, filters)).order_by(table.c.id)
    return (await session.execute(statement)).mappings().all()


async def lock_record(session, table, **filters):
    statement = select(table).where(*predicates(table, filters)).with_for_update()
    return (await session.execute(statement)).mappings().one_or_none()


async def insert_record(session, table, **values):
    statement = insert(table).values(id=uuid4(), **values).returning(*table.c)
    return (await session.execute(statement)).mappings().one()


async def create(session, table, validate: Callable, **values):
    try:
        await validate(session, values)
        return await insert_record(session, table, **values)
    except IntegrityError as exc:
        raise IdentityConflict(
            "identity or binding already exists or references an invalid record"
        ) from exc


async def patch(session, table, filters, **values):
    statement = update(table).where(*predicates(table, filters))
    result = await session.execute(statement.values(**values).returning(*table.c))
    return result.mappings().one_or_none()


async def transition(
    session, table, scope: Mapping[str, Any], record_id: UUID, status: str
):
    filters = {**scope, "id": record_id}
    statement = (
        update(table)
        .where(*predicates(table, filters), table.c.status.in_(LIFECYCLE[status]))
        .values(status=status)
        .returning(*table.c)
    )
    row = (await session.execute(statement)).mappings().one_or_none()
    if row is not None:
        return row
    exists = select(table.c.id).where(*predicates(table, filters))
    if await session.scalar(exists) is not None:
        raise IdentityConflict("invalid identity lifecycle transition")
    return None


async def unbind(session, table, **filters) -> bool:
    result = await session.execute(delete(table).where(*predicates(table, filters)))
    return bool(result.rowcount)
