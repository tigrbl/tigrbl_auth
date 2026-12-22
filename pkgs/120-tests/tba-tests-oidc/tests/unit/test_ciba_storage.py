"""Cross-package CIBA persistence and enrolled-device exercises."""

import secrets
from concurrent.futures import ThreadPoolExecutor
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from tba_durability_oidc_state.operations.sqlite_state import SQLiteState
from tba_protocol_oidc.standards.ciba import Client, Provider, GRANT, CibaError


@pytest.fixture
def workers(tmp_path):
    key = AESGCM.generate_key(bit_length=256)
    path = tmp_path / "state.db"
    now = [1000]

    def start(mode="poll", issuer="https://op.test", signing=None, secret=key):
        return Provider(
            issuer,
            [Client("app", mode, "https://client.test/cb", signing_alg=signing)],
            clock=lambda: now[0],
            store=SQLiteState(path, AESGCM(secret)),
            route_devices=True,
            resolve=lambda c, k, v: v,
            issue_access=lambda ch: {"access_token": secrets.token_urlsafe()},
            sign_id=lambda claims: secrets.token_urlsafe(),
            verify_request=lambda c, j: dict(
                params(), iss="app", aud=issuer, nbf=999, iat=999, exp=1100, jti="once"
            ),
        )

    return start, now, path


def params(user="alice"):
    return dict(login_hint=user, scope="openid", binding_message="paired-message")


def enroll(op, user="alice", end=1200):
    return op.enroll(user, user + "-key", ["app"], expires_at=end)


def test_device_isolation_and_revocation(workers):
    start, now, path = workers
    op = start()
    a = enroll(op)
    b = enroll(op, "bob", 1002)
    with pytest.raises(CibaError, match="unknown_user_id"):
        op.start("app", params("other"))
    with pytest.raises(CibaError, match="ambiguous_device"):
        enroll(op)
    for user in ("alice", "bob", "alice"):
        op.start("app", params(user))
    items = start().inbox(a)
    assert len(items) == 2 and len(start().inbox(b)) == 1
    tx, ch = items[0]
    with pytest.raises(CibaError):
        start().decide(ch, verified_subject="alice", approved=True)
    with pytest.raises(CibaError):
        start().complete(b, tx, lambda *_: True)
    with pytest.raises(CibaError):
        start(issuer="https://other.test").inbox(a)
    with pytest.raises(InvalidTag):
        start(secret=secrets.token_bytes(32)).inbox(a)
    assert all(
        value.encode() not in path.read_bytes()
        for value in (a, tx, ch.auth_req_id, ch.binding_message)
    )
    op.revoke(a)
    with pytest.raises(CibaError):
        start().complete(a, tx, lambda *_: True)
    now[0] += 2
    with pytest.raises(CibaError):
        start().inbox(b)


def test_restart_poll_and_one_time_redemption(workers):
    start, now, _ = workers
    device = enroll(start())
    _, ch = start().start("app", params())
    tx, _ = start().inbox(device)[0]
    grant = {"grant_type": GRANT, "auth_req_id": ch.auth_req_id}

    def redeem(_):
        try:
            return start().redeem("app", grant)["token_type"]
        except CibaError as e:
            return e.error

    assert redeem(0) == "authorization_pending"
    assert redeem(0) == "slow_down"

    def verify(c, t, key):
        assert (c, t, key) == (ch, tx, "alice-key")
        return True

    start().complete(device, tx, verify)
    with pytest.raises(CibaError):
        start().complete(device, tx, verify)
    now[0] += 11
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(redeem, range(6)))
    assert results.count("Bearer") == 1 and results.count("invalid_grant") == 5


@pytest.mark.parametrize("approved", [True, False])
def test_push_restart_and_retry(workers, approved):
    start, now, _ = workers

    def op():
        return start("push")

    device = enroll(op())
    _, ch = op().start(
        "app", dict(params(), client_notification_token=secrets.token_urlsafe())
    )
    tx, _ = op().inbox(device)[0]
    op().complete(device, tx, lambda *_: approved)
    ident = ch.auth_req_id
    deliveries = []

    def send(*args):
        assert op().notifications() == []
        deliveries.append(args)
        return 503 if len(deliveries) == 1 else 204

    assert op().notify(ident, send) == 503
    assert op().notifications() == [ident]
    assert op().notify(ident, send) == 204
    assert deliveries[0] == deliveries[1]
    assert ("access_token" in deliveries[0][2]) == approved
    assert op().notifications() == []


def test_signed_replay_survives_restart(workers):
    start, _, _ = workers
    op = start(signing="RS256")
    enroll(op)
    op.start("app", {"request": "verified"})
    with pytest.raises(CibaError):
        start(signing="RS256").start("app", {"request": "verified"})
