"""Exercise the actual SQL replay provider with independent database sessions."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from tba_contracts_identity.replay import ReplayKey, ReplayReservationRequest
from tba_server_identity.composition.runtime_assembly import DatabaseReplayProvider
from tba_storage_replay_protection.tables import ReplayReservation


def test_atomic_replay_across_sessions_and_restart(tmp_path):
    url = f"sqlite:///{tmp_path / 'reservations.db'}"
    options = {"schema_translate_map": {"authn": None}}
    engine = create_engine(url, execution_options=options)
    ReplayReservation.__table__.create(engine)
    key = ReplayKey("oauth.client_assertion", "id", issuer="client")
    now = datetime.now(timezone.utc)
    request = ReplayReservationRequest(key, now + timedelta(minutes=5))
    barrier = Barrier(4)

    def reserve(_):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            result = asyncio.run(DatabaseReplayProvider(db).check_and_reserve(request))
            if result.accepted:
                db.commit()
            return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(reserve, range(4)))
    assert sum(r.accepted for r in results) == 1
    assert sum(r.duplicate for r in results) == 3
    engine.dispose()

    reopened = create_engine(url, execution_options=options)
    with Session(reopened) as db:
        result = asyncio.run(DatabaseReplayProvider(db).check_and_reserve(request))
        assert result.duplicate
        db.execute(
            ReplayReservation.__table__.update().values(expires_at=now - timedelta(seconds=1))
        )
        db.commit()
        provider = DatabaseReplayProvider(db)
        assert asyncio.run(provider.check_and_reserve(request)).accepted
        assert asyncio.run(provider.check_and_reserve(request)).duplicate
    reopened.dispose()
