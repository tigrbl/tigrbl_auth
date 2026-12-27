"""Protocol tests use a private in-memory issuer. The integration demo uses signed ID tokens."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import secrets
import pytest
from tba_protocol_oidc.standards.ciba import (
    Client,
    Provider,
    Transaction,
    GRANT,
    REQUEST_CLAIM,
    REFRESH_CLAIM,
    CibaError,
    discovery,
    endpoint,
    form,
)

ISS = "https://op.example"


def fixture(mode="poll"):
    clock = [1000]
    client = Client.register(
        "app",
        {
            "backchannel_token_delivery_mode": mode,
            "backchannel_client_notification_endpoint": "https://rp.example/callback",
            "grant_types": [GRANT] if mode != "push" else [],
        },
    )
    tokens = {}

    def sign(claims):
        ident = secrets.token_urlsafe()
        tokens[ident] = claims
        return ident

    provider = Provider(
        ISS,
        [client, Client("other", "poll")],
        clock=lambda: clock[0],
        resolve=lambda c, k, v: "42" if v == "alex" else None,
        sign_id=sign,
        issue_access=lambda ch: {"access_token": "abc", "refresh_token": "def"},
    )
    tx = Transaction(
        client, ISS, "42", verify_id=tokens.__getitem__, clock=lambda: clock[0]
    )
    params = tx.parameters("alex", "match 793")
    reply, ch = provider.start("app", params)
    tx.accepted(reply)
    return provider, tx, ch, params, clock


def grant(ch):
    return {"grant_type": GRANT, "auth_req_id": ch.auth_req_id}


@pytest.mark.parametrize("mode", ["poll", "ping", "push"])
def test_delivery(mode):
    op, rp, ch, _, _ = fixture(mode)
    assert mode in discovery(ISS)["backchannel_token_delivery_modes_supported"]
    op.decide(ch, verified_subject="42", approved=True)

    def post(params):
        return op.redeem("app", params)

    if mode == "poll":
        assert rp.exchange(post)["sub"] == "42"
    else:
        with pytest.raises(CibaError):
            rp.exchange(post)
        received = []

        def send(url, headers, payload):
            assert url == "https://rp.example/callback"
            with pytest.raises(CibaError):
                rp.callback("Bearer other", payload)
            with pytest.raises(CibaError):
                rp.callback(
                    headers["Authorization"], dict(payload, auth_req_id="wrong")
                )
            if mode == "push":
                for name in ("access_token", "refresh_token"):
                    with pytest.raises(CibaError):
                        rp.callback(
                            headers["Authorization"], dict(payload, **{name: "changed"})
                        )
            received.append(rp.callback(headers["Authorization"], payload))
            with pytest.raises(CibaError):
                rp.callback(headers["Authorization"], payload)
            return 204

        assert op.notify(ch.auth_req_id, send) == 204
        if mode == "ping":
            assert received == [None]
            assert rp.exchange(post)["sub"] == "42"
        else:
            assert (
                received[0][REQUEST_CLAIM] == ch.auth_req_id
                and received[0][REFRESH_CLAIM]
            )
    with pytest.raises(CibaError):
        op.redeem("app", grant(ch))
    with pytest.raises(CibaError):
        op.decide(ch, verified_subject="42", approved=True)


def test_pending_rate_limit_and_expiry():
    op, rp, ch, params, now = fixture()
    with pytest.raises(CibaError, match="invalid_grant"):
        op.redeem("other", grant(ch))
    with pytest.raises(CibaError, match="authorization_pending"):
        op.redeem("app", grant(ch))
    now[0] += 2
    with pytest.raises(CibaError, match="slow_down"):
        op.redeem("app", grant(ch))
    now[0] += 10
    with pytest.raises(CibaError, match="authorization_pending"):
        op.redeem("app", grant(ch))
    now[0] = ch.expires_at
    with pytest.raises(CibaError, match="expired_token"):
        op.redeem("app", grant(ch))
    with pytest.raises(CibaError):
        op.decide(ch, verified_subject="42", approved=True)


@pytest.mark.parametrize("mode", ["poll", "ping", "push"])
def test_denial(mode):
    op, rp, ch, _, _ = fixture(mode)
    with pytest.raises(CibaError):
        op.decide(ch, verified_subject="other", approved=True)
    with pytest.raises(CibaError):
        op.decide(
            replace(ch, binding_message="substitution"),
            verified_subject="42",
            approved=True,
        )
    op.decide(ch, verified_subject="42", approved=False)

    def send(url, headers, data):
        assert rp.callback(headers["Authorization"], data) is None
        return 204

    if mode != "poll":
        op.notify(ch.auth_req_id, send)
    if mode == "push":
        assert rp.closed and rp.error == "access_denied"
    else:
        with pytest.raises(CibaError, match="access_denied"):
            rp.exchange(lambda p: op.redeem("app", p))


@pytest.mark.parametrize(
    "extra",
    [
        {"scope": "profile"},
        {"login_hint": ""},
        {"login_hint_token": "second"},
        {"binding_message": "x\n"},
        {"requested_expiry": "0"},
        {"login_hint": "unknown"},
        {"client_notification_token": "short"},
        {"client_id": "other"},
    ],
)
def test_invalid(extra):
    op, _, _, params, _ = fixture("ping")
    with pytest.raises(CibaError):
        op.start("app", params | extra)


def test_single_redemption():
    op, _, ch, _, _ = fixture()
    op.decide(ch, verified_subject="42", approved=True)

    def run(_):
        try:
            return bool(op.redeem("app", grant(ch)))
        except CibaError:
            return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(run, range(16))) == 1


def test_retry_same_tokens():
    op, _, ch, _, _ = fixture("push")
    op.decide(ch, verified_subject="42", approved=True)
    sent = []

    def send(_, headers, body):
        sent.append(body)
        return 503 if len(sent) == 1 else 200

    assert op.notify(ch.auth_req_id, send) == 503
    assert op.notify(ch.auth_req_id, send) == 200
    assert sent[0] == sent[1]
    with pytest.raises(CibaError):
        op.notify(ch.auth_req_id, send)


def test_transport_and_signed_request_replay():
    op, _, _, params, now = fixture()
    with pytest.raises(CibaError):
        form(b"scope=a&scope=b")
    with pytest.raises(CibaError):
        Client("app", "push", "http://insecure.example")
    status, headers, error = endpoint(
        op,
        "/token",
        authorization="",
        body=b"",
        content_type="application/x-www-form-urlencoded",
        authenticate=lambda *_: None,
        on_request=None,
    )
    assert (
        status == 401
        and headers["Cache-Control"] == "no-store"
        and error["error"] == "invalid_client"
    )
    op.clients["app"] = Client("app", "poll", signing_alg="RS256")
    op.verify_request = lambda client, jwt: dict(
        params, iss="app", aud=ISS, nbf=999, iat=999, exp=1010, jti="unique"
    )
    op.start("app", {"request": "verified"})
    with pytest.raises(CibaError):
        op.start("app", {"request": "verified"})
    with pytest.raises(CibaError):
        op.start("app", params)


def test_discovery_requires_routes_and_opt_in(monkeypatch):
    from types import SimpleNamespace
    from tba_protocol_oidc.standards.discovery_metadata import build_openid_config

    from tba_protocol_oauth.standards import jwt_client_auth

    monkeypatch.setattr(
        jwt_client_auth,
        "settings",
        SimpleNamespace(enable_rfc7523=False, enable_rfc8705=False),
    )
    enabled = {"/token"}
    deployment = SimpleNamespace(
        issuer=ISS,
        profile="default",
        flags={},
        active_capabilities=(),
        route_enabled=enabled.__contains__,
        flag_enabled=lambda _name: False,
        capability_enabled=lambda _name: False,
    )
    key = "backchannel_authentication_endpoint"
    assert key not in build_openid_config(deployment)
    deployment.flags["enable_ciba"] = True
    assert key not in build_openid_config(deployment)
    enabled.add("/bc-authorize")
    config = build_openid_config(deployment)
    assert config[key] == ISS + "/bc-authorize"
    assert GRANT in config["grant_types_supported"]


def test_authentication_before_dispatch():
    op, _, _, _, _ = fixture()

    def fail(*_):
        raise AssertionError("must not dispatch")

    status, headers, error = endpoint(
        op,
        "/bc-authorize",
        authorization="",
        body=b"scope=openid&login_hint=alex&client_id=app",
        content_type="application/x-www-form-urlencoded",
        authenticate=lambda *_: None,
        on_request=fail,
    )
    assert status == 401 and error["error"] == "invalid_client"
    with pytest.raises(CibaError):
        form(b"login_hint=%GG")


@pytest.mark.parametrize("bad", ["iss", "aud", "sub", "exp", REQUEST_CLAIM])
def test_push_rejects_changed_claims(bad):
    op, tx, ch, _, _ = fixture("push")
    op.decide(ch, verified_subject="42", approved=True)
    verify = tx.verify_id
    tx.verify_id = lambda token: dict(verify(token), **{bad: "wrong"})

    def send(url, headers, body):
        with pytest.raises(CibaError):
            tx.callback(headers["Authorization"], body)
        return 400

    assert op.notify(ch.auth_req_id, send) == 400
    assert not tx.closed
