from dataclasses import replace

import pytest
import tba_protocol_webauthn as rp
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.hashes import SHA256
from fido2.server import Fido2Server
from fido2.webauthn import PublicKeyCredentialRpEntity
from tba_contracts_public_key_authentication.authenticator import CeremonyRequest
from tba_provider_authenticator_webauthn_local import LocalWebAuthnAuthenticator, encode

q = CeremonyRequest("example.test", "https://example.test", b"x" * 32, b"me", 100)


class Host:
    records = ()

    def confirm(self, *args):
        return True, True

    def cancelled(self):
        return False

    def select(self, ids):
        return ids[0]

    def list_for(self, *args):
        return self.records

    def insert(self, r):
        self.records = (r,)
        return True

    def advance(self, r):
        if self.records != (r,):
            return False
        self.records = (replace(r, counter=r.counter + 1),)
        return True

    def create_es256(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        pub = self.key.public_key().public_numbers()
        return "key", pub.x.to_bytes(32, "big"), pub.y.to_bytes(32, "big")

    def sign_es256(self, handle, data):
        return self.key.sign(data, ec.ECDSA(SHA256()))


@pytest.mark.unit
def test_interop():
    h = Host()
    a = LocalWebAuthnAuthenticator(
        store=h, signer=h, interaction=h, allowed_origins=[q.origin], clock=lambda: 10
    )
    server = Fido2Server(
        PublicKeyCredentialRpEntity(id=q.rp_id, name="demo"),
        verify_top_origin=lambda *_: False,
    )
    _, state = server.register_begin(
        {"id": q.user, "name": "me", "displayName": "me"}, challenge=q.challenge
    )
    reg = a.create(q)
    credential = server.register_complete(
        state, reg.wire(registration=True)
    ).credential_data
    source = rp.verify_registration_response(
        rp.PublicKeyCredential(
            encode(reg.raw_id),
            reg.raw_id,
            rp.AuthenticatorAttestationResponse(reg.client_data, reg.payload),
        ),
        expected=rp.RegistrationExpectation(
            "create", "tenant", "me", q.rp_id, q.origin, q.challenge, q.user
        ),
    ).credential
    req = replace(q, challenge=b"y" * 32, credential_ids=(reg.raw_id,))
    _, state = server.authenticate_begin([credential], challenge=req.challenge)
    result = a.assert_user(req)
    assert (
        server.authenticate_complete(
            state, [credential], result.wire(registration=False)
        )
        == credential
    )
    assertion = rp.PublicKeyCredential(
        encode(result.raw_id),
        result.raw_id,
        rp.AuthenticatorAssertionResponse(
            result.client_data, result.authenticator_data, result.payload, q.user
        ),
    )
    assert (
        rp.verify_authentication_response(
            assertion,
            expected=rp.AuthenticationExpectation(
                "get", q.rp_id, q.origin, req.challenge, source
            ),
        ).sign_count
        == 1
    )
    with pytest.raises(PermissionError):
        a.assert_user(replace(req, rp_id="wrong.test"))
    h.confirm = lambda *args: (True, False)
    with pytest.raises(PermissionError):
        a.assert_user(req)
    h.cancelled = lambda: True
    with pytest.raises(PermissionError):
        a.create(q)
