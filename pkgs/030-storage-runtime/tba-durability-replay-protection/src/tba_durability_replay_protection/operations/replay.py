"""Atomic durable replay reservation operation."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from tba_contracts_identity.replay import (
    ReplayReservationRequest,
    ReplayReservationResult,
    ReplayStoreDescriptor,
)
from tba_storage_replay_protection.tables import ReplayReservation
from tba_bases_replay import ReplayReservationBase

from tigrbl import database_from_context, maybe_await


DURABLE_REPLAY_DESCRIPTOR = ReplayStoreDescriptor(
    provider_id="replay:sql",
    persistence="durable",
    atomic_reservation=True,
    namespaces=("*",),
    tenant_isolation="key-scoped optional tenant identifier",
    expiry="required timezone-aware expires_at",
    retention="until expires_at plus operator purge interval",
    purge="expired rows are replaceable; scheduled purge is operator-owned",
    audit="reservation outcome exposes provider and digest",
    availability="database transaction and unique-constraint availability",
)


def _request(ctx: Mapping[str, Any]) -> ReplayReservationRequest:
    value = ctx.get("payload", ctx.get("request"))
    if not isinstance(value, ReplayReservationRequest):
        raise TypeError("replay operation payload must be ReplayReservationRequest")
    return value


async def check_and_reserve(ctx: Mapping[str, Any]) -> ReplayReservationResult:
    """Reserve a replay digest using the table's unique constraint."""

    request = _request(ctx)
    db = database_from_context(ctx)
    digest = ReplayReservationBase.digest_key(request.key)
    now = datetime.now(timezone.utc)
    if request.expires_at <= now:
        raise ValueError("reservation expiry must be in the future")

    # Only replace an expired reservation. The conflict predicate runs under
    # the database's write lock, including when two workers race at expiry.
    table = ReplayReservation.__table__
    dialect = db.get_bind().dialect.name
    insert = {"postgresql": postgres_insert, "sqlite": sqlite_insert}.get(dialect)
    if insert is None:
        raise RuntimeError(f"unsupported replay database: {dialect}")
    values = {
        "namespace": request.key.namespace,
        "key_digest": digest,
        "tenant_id": request.key.tenant_id,
        "issuer": request.key.issuer,
        "expires_at": request.expires_at,
        "reservation_context": dict(request.context),
    }
    statement = (
        insert(table)
        .values(**values)
        .on_conflict_do_update(
            index_elements=[table.c.key_digest],
            set_=values,
            where=table.c.expires_at <= now,
        )
        .returning(table.c.key_digest)
    )
    result = await maybe_await(db.execute(statement))
    accepted = result.scalar_one_or_none() is not None
    return ReplayReservationResult(
        accepted,
        digest,
        request.expires_at,
        duplicate=not accepted,
        provider_id=DURABLE_REPLAY_DESCRIPTOR.provider_id,
    )


__all__ = ["DURABLE_REPLAY_DESCRIPTOR", "check_and_reserve"]
