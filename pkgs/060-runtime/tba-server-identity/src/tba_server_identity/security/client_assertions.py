"""Bind OAuth client assertions to the server's durable replay provider."""

from tigrbl import maybe_await

from tba_capability_replay_protection import ReplayProtectionCapability
from tba_protocol_oauth.standards.jwt_assertion_replay import (
    CLIENT_ASSERTION_NAMESPACE,
    ReplayUnavailable,
    reserve_client_assertion,
)
from tba_server_identity.composition.runtime_assembly import DatabaseReplayProvider


async def consume_client_assertion(db, client, claims) -> None:
    await reserve_client_assertion(
        claims,
        tenant_id=str(client.tenant_id) if client.tenant_id is not None else None,
        replay=ReplayProtectionCapability(
            DatabaseReplayProvider(db), namespaces=(CLIENT_ASSERTION_NAMESPACE,)
        ),
    )
    # Both callers have only read registration data at this point. Finish
    # authentication before grant or PAR processing opens its own transaction.
    try:
        await maybe_await(db.commit())
    except Exception as exc:
        raise ReplayUnavailable from exc
