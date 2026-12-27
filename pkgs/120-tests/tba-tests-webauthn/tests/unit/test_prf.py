from hashlib import sha256
from types import SimpleNamespace

import pytest
from tba_protocol_webauthn import (
    ExtensionRegistry,
    WebAuthnConfiguration,
    build_creation_options,
    build_request_options,
    prf_capability,
    prf_salts,
    validate_prf,
)

CONFIG = WebAuthnConfiguration(version="level-3", enabled_features=frozenset({"prf"}))


def test_registration_opt_in():
    kw = dict(
        rp_id="example.test",
        rp_name="Test",
        user_name="user",
        user_handle=b"id",
        user_display_name="User",
    )
    assert build_creation_options(**kw).extensions == {}
    with pytest.raises(ValueError):
        build_creation_options(**kw, prf={})
    assert build_creation_options(**kw, prf={}, configuration=CONFIG).extensions == {
        "prf": {}
    }
    with pytest.raises(ValueError):
        build_creation_options(**kw, prf={"evalByCredential": {}}, configuration=CONFIG)
    with pytest.raises(ValueError):
        WebAuthnConfiguration(enabled_features=frozenset({"prf"}))


def test_per_credential_and_fallback():
    data = {
        "eval": {"first": "YQ"},
        "evalByCredential": {"Yg": {"first": b"b", "second": b"c"}},
    }
    ids = (b"a", b"b")
    opts = build_request_options(
        rp_id="example.test",
        allowed_credentials=tuple(
            SimpleNamespace(external_id=i, transports=()) for i in ids
        ),
        prf=data,
        configuration=CONFIG,
    )
    assert opts.extensions == ExtensionRegistry().validate(
        {"prf": data}, allowed=frozenset({"prf"}), allowed_ids=ids
    )
    for selected, expected in [(b"a", [b"a"]), (b"b", [b"b", b"c"])]:
        assert prf_salts(data, credential_id=selected, allowed_ids=ids) == tuple(
            sha256(b"WebAuthn PRF\0" + s).digest() for s in expected
        )


@pytest.mark.parametrize(
    "bad",
    [
        {"eval": {"second": b"x"}},
        {"eval": {"first": "!"}},
        {"evalByCredential": {"": {"first": b""}}},
        {"evalByCredential": {"YQ==": {"first": b""}}},
        {"evalByCredential": {"Yg": {"first": b""}}},
    ],
)
def test_invalid_inputs(bad):
    with pytest.raises(ValueError):
        validate_prf(bad, allowed_ids=(b"a",))


def test_result_minimization():
    results = {"first": b"A" * 32, "second": b"B" * 32}
    assert prf_capability({"enabled": True, "results": results}, creation=True) == {
        "enabled": True
    }
    assert prf_capability({"results": results}, creation=False) == {}
    assert prf_capability({"enabled": False}, creation=True) == {"enabled": False}
    with pytest.raises(ValueError):
        prf_capability({"results": {"first": b"bad"}}, creation=False)
