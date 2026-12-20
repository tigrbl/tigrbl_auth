import pytest
from tba_provider_security_signing_pqc import composite


def test_ssh_wire():
    public, secret = composite.generate()
    key = composite.public_blob(public)
    blob = composite.sign_blob(secret, b"payload")
    assert composite.verify_blob(key, b"payload", blob)
    assert not composite.verify_blob(key, b"other", blob)
    for pos in (4, 27, -1):
        broken = bytearray(blob)
        broken[pos] ^= 1
        assert not composite.verify_blob(key, b"payload", bytes(broken))
    assert not composite.verify_blob(key, b"payload", blob + b"x")
    assert not composite.verify_blob(key[:-1], b"payload", blob)


@pytest.mark.parametrize(
    "alg,size",
    [
        ("ML-DSA-44", 2420),
        ("ML-DSA-65", 3309),
        ("ML-DSA-87", 4627),
        ("ssh-mldsa44-ed25519", 2484),
        ("mldsa44-ed25519", 2484),
    ],
)
def test_signatures(alg, size):
    import tba_provider_security_signing_pqc as api

    pair = api.generate_pqc_signature_keypair(algorithm=alg)
    assert pair.algorithm in api.PQCSigningProvider().supports().algs
    sig = api.sign_pqc_payload(b"data", pair.secret_key, algorithm=alg)
    assert len(sig) == size
    assert api.verify_pqc_signature(b"data", sig, pair.public_key, algorithm=alg)
    assert not api.verify_pqc_signature(b"other", sig, pair.public_key, algorithm=alg)
