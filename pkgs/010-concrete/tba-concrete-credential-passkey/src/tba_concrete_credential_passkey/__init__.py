from dataclasses import dataclass, field

from tba_bases_authentication_credential import CredentialBase
from tba_contracts_identity.credentials import CredentialKind
from tba_primitives_identity import new_model_id, required_text


@dataclass(frozen=True, slots=True, kw_only=True)
class PasskeyCredential(CredentialBase):
    id: str = field(default_factory=new_model_id)
    kind: CredentialKind = field(default=CredentialKind.PASSKEY_WEBAUTHN, init=False)
    credential_id: str
    public_key: str
    sign_count: int = 0

    def authenticator_ref(self, *, target, lookup):
        ref = lookup(target, self.credential_id, self.public_key)
        if ref.namespace != target.tenant or self.status.value != "active":
            raise PermissionError()
        return ref

    def __post_init__(self):
        cid = required_text(self.credential_id, "credential id")
        key = required_text(self.public_key, "public key")
        object.__setattr__(self, "credential_id", cid)
        object.__setattr__(self, "public_key", key)
        object.__setattr__(self, "public_id", self.public_id or cid)
        object.__setattr__(
            self,
            "metadata",
            {
                **dict(self.metadata),
                "credential_id": cid,
                "public_key": key,
                "sign_count": int(self.sign_count),
            },
        )
        CredentialBase.__post_init__(self)


__all__ = ["PasskeyCredential"]
