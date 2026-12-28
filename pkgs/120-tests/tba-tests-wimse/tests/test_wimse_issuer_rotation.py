import json

from tba_tests_workload_credential_conformance.wheels import run_installed

WIMSE = (
    "tba-profile-workload-credential-wimse-wit",
    "tba-profile-workload-proof-wimse-wpt",
)


def exercise_wit_rotation():
    import base64

    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from tba_profile_workload_credential_wimse_wit import verify_wit

    def encode(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

    def create_key(kid):
        private = ec.generate_private_key(ec.SECP256R1())
        numbers = private.public_key().public_numbers()
        return private, {
            "kid": kid,
            "alg": "ES256",
            "kty": "EC",
            "crv": "P-256",
            "x": encode(numbers.x.to_bytes(32, "big")),
            "y": encode(numbers.y.to_bytes(32, "big")),
        }

    def token(key, jwk):
        header = {"alg": "ES256", "kid": jwk["kid"], "typ": "wit+jwt"}
        claims = {
            "sub": "wimse://example.org/workload",
            "exp": 200,
            "cnf": {"jwk": confirmation},
        }
        message = ".".join(
            encode(json.dumps(value).encode()) for value in (header, claims)
        )
        r, s = utils.decode_dss_signature(
            key.sign(message.encode(), ec.ECDSA(hashes.SHA256()))
        )
        return message + "." + encode(r.to_bytes(32, "big") + s.to_bytes(32, "big"))

    _, confirmation = create_key("workload")
    old, old_jwk = create_key("old")
    new, new_jwk = create_key("new")
    old_wit, new_wit = token(old, old_jwk), token(new, new_jwk)
    trust = {"example.org": [old_jwk, new_jwk]}
    assert verify_wit(old_wit, trust_by_domain=trust, now=100).jwt.integrity_verified
    assert verify_wit(new_wit, trust_by_domain=trust, now=100).jwt.integrity_verified
    trust["example.org"] = [new_jwk]
    assert verify_wit(new_wit, trust_by_domain=trust, now=100).jwt.integrity_verified
    try:
        verify_wit(old_wit, trust_by_domain=trust, now=100)
    except ValueError as error:
        assert "signing key" in str(error)
    else:
        raise AssertionError("retired WIT issuer remained trusted")


def test_t2_wit_issuer_rotation(wheelhouse, tmp_path, record_property):
    inventory = run_installed(
        wheelhouse, tmp_path, WIMSE, (exercise_wit_rotation,), ("spiffe", "spire")
    )
    record_property("wheel_inventory", json.dumps(inventory, sort_keys=True))
