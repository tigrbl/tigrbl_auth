"""ES256 local authenticator with none attestation and single-device credentials."""

import json
import secrets
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256

import cbor2
from tba_bases_public_key_authentication.authenticator import LocalAuthenticatorBase
from tba_contracts_public_key_authentication.authenticator import LocalCredential


def encode(value):
    return urlsafe_b64encode(value).decode().rstrip("=")


@dataclass(frozen=True)
class Response:
    raw_id: bytes
    client_data: bytes
    authenticator_data: bytes
    payload: bytes

    def wire(self, *, registration):
        result = {"clientDataJSON": encode(self.client_data)}
        if registration:
            result["attestationObject"] = encode(self.payload)
        else:
            result.update(
                authenticatorData=encode(self.authenticator_data),
                signature=encode(self.payload),
            )
        return {
            "id": encode(self.raw_id),
            "rawId": encode(self.raw_id),
            "type": "public-key",
            "response": result,
        }


def client_data(q, operation):
    return json.dumps(
        {
            "type": "webauthn." + operation,
            "challenge": encode(q.challenge),
            "origin": q.origin,
            "crossOrigin": False,
        },
        separators=(",", ":"),
    ).encode()


class LocalWebAuthnAuthenticator(LocalAuthenticatorBase):
    def create(self, q):
        flags = self.flags(q, "create")
        if any(
            r.credential_id in q.credential_ids
            for r in self.store.list_for(q.rp_id, q.user)
        ):
            raise PermissionError("excluded")
        ident = secrets.token_bytes(32)
        handle, x, y = self.signer.create_es256()
        try:
            if len(x) != 32 or len(y) != 32:
                raise ValueError("invalid coordinates")
            pub = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: x, -3: y}, canonical=True)
            data = (
                sha256(q.rp_id.encode()).digest()
                + bytes([flags | 64])
                + bytes(20)
                + len(ident).to_bytes(2, "big")
                + ident
                + pub
            )
            obj = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})
            self.check(q)
            if (
                self.store.insert(LocalCredential(q.rp_id, q.user, ident, handle))
                is not True
            ):
                raise PermissionError()
        except Exception:
            self.signer.destroy(handle)
            raise
        return Response(ident, client_data(q, "create"), data, obj)

    def assert_user(self, q):
        flags = self.flags(q, "get")
        candidates = {
            x.credential_id: x
            for x in self.store.list_for(q.rp_id, q.user)
            if x.rp_id == q.rp_id
            and x.user == q.user
            and (not q.credential_ids or x.credential_id in q.credential_ids)
        }
        if not candidates:
            raise PermissionError()
        record = candidates.get(self.interaction.select(tuple(candidates)))
        if record is None:
            raise PermissionError()
        self.check(q)
        data = (
            sha256(q.rp_id.encode()).digest()
            + bytes([flags])
            + (record.counter + 1).to_bytes(4, "big")
        )
        client = client_data(q, "get")
        signature = self.signer.sign_es256(
            record.handle, data + sha256(client).digest()
        )
        self.check(q)
        if self.store.advance(record) is not True:
            raise PermissionError("stale credential")
        return Response(record.credential_id, client, data, signature)
