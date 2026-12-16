"""RFC 7523 client authentication replay policy."""

from datetime import datetime, timezone
import time
from unittest.mock import AsyncMock

import pytest

from tba_protocol_oauth.standards.jwt_assertion_replay import (
    ReplayUnavailable,
    reserve_client_assertion,
)
from tba_contracts_identity.replay import ReplayReservationResult
from tba_provider_replay_memory import MemoryReplayProvider


@pytest.mark.asyncio
async def test_replay_scope_and_clock_skew():
    provider = MemoryReplayProvider()
    now = int(time.time())
    claims = {"iss": "a", "jti": "id", "exp": now - 5}

    async def reserve(tenant, issuer):
        await reserve_client_assertion(
            dict(claims, iss=issuer), tenant_id=tenant, replay=provider
        )

    await reserve("one", "a")
    await reserve("one", "b")
    await reserve("two", "a")
    with pytest.raises(ValueError, match="already used"):
        await reserve("one", "a")


@pytest.mark.asyncio
async def test_expiry_and_indeterminate_result():
    exp = int(time.time()) + 120
    expiry = datetime.fromtimestamp(exp + 30, timezone.utc)
    provider = AsyncMock()
    provider.check_and_reserve.return_value = ReplayReservationResult(False, "digest", expiry)
    claims = {"iss": "a", "jti": "id", "exp": exp}
    with pytest.raises(ReplayUnavailable):
        await reserve_client_assertion(claims, tenant_id=None, replay=provider)
    request = provider.check_and_reserve.await_args.args[0]
    assert request.expires_at == expiry
    assert request.key.namespace == "oauth.client_assertion"


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [{"exp": 0}, {"exp": 10**40}, {"jti": ""}, {"iss": ""}])
async def test_invalid_claims_do_not_consume_reservations(invalid):
    provider = AsyncMock()
    claims = {"iss": "a", "jti": "id", "exp": int(time.time()) + 120}
    with pytest.raises(ValueError):
        await reserve_client_assertion(claims | invalid, tenant_id="one", replay=provider)
    provider.check_and_reserve.assert_not_awaited()


@pytest.mark.asyncio
async def test_client_assertion_survives_downstream_rollback(tmp_path):
    from types import SimpleNamespace

    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from tba_server_identity.security.client_assertions import consume_client_assertion
    from tba_storage_replay_protection.tables import ReplayReservation

    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'replay.db'}",
        execution_options={"schema_translate_map": {"authn": None}},
    )
    client = SimpleNamespace(tenant_id="tenant")
    claims = {"iss": "client", "jti": "id", "exp": int(time.time()) + 120}
    try:
        async with engine.begin() as conn:
            await conn.run_sync(ReplayReservation.__table__.create)
        async with AsyncSession(engine) as db:
            await consume_client_assertion(db, client, claims)
            await db.rollback()
        async with AsyncSession(engine) as db:
            with pytest.raises(ValueError, match="already used"):
                await consume_client_assertion(db, client, claims)
    finally:
        await engine.dispose()
