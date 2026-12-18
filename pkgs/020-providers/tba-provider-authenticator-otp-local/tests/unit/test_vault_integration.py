import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from tba_contracts_identity.authenticators import AuthenticationRequest
from tba_provider_authenticator_otp_local import OtpLocalAuthenticator, OTPProfile


@pytest.mark.unit
def test_budget():
    assert not OtpLocalAuthenticator().accept(
        "0", None, reserve_attempt=lambda: False, consume=lambda _: True
    )


@pytest.mark.unit
def test_durable_counter(tmp_path):
    path = tmp_path / "factor.db"
    with sqlite3.connect(path) as db:
        db.execute("create table factor(counter integer, attempts integer)")
        db.execute("insert into factor values (0, 3)")

    def update(sql, params=()):
        with sqlite3.connect(path) as db:
            return db.execute(sql, params).rowcount == 1

    def resolve(request):
        return {
            "profile": OTPProfile("hotp"),
            "secret": b"12345678901234567890",
            "position": 0,
            "reserve_attempt": lambda: update(
                "update factor set attempts=attempts-1 where attempts>0"
            ),
            "consume": lambda step: update(
                "update factor set counter=counter+1 where counter=?", (step,)
            ),
        }

    def run(_):
        return asyncio.run(
            OtpLocalAuthenticator(resolve_factor=resolve).authenticate(
                AuthenticationRequest(
                    tenant_id="t", credential_id="factor", presented_secret="755224"
                )
            )
        ).succeeded

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(run, range(2))) == 1
    assert not run(None)
