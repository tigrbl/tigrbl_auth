from dataclasses import dataclass, field

from tba_bases_authentication_credential import CredentialBase
from tba_contracts_identity.credentials import CredentialKind
from tba_primitives_identity import new_model_id


@dataclass(frozen=True, slots=True, kw_only=True)
class ClientSecretCredential(CredentialBase):
    def bind(self, *, reference, target, constraints, client_id, issuer):
        if not target.origin.startswith("https://") or not (
            client_id == self.principal_id and issuer == target.origin
        ):
            raise PermissionError("credential policy mismatch")
        return self.project(reference=reference, target=target, constraints=constraints)

    id: str = field(default_factory=new_model_id)
    kind: CredentialKind = field(default=CredentialKind.CLIENT_SECRET, init=False)


__all__ = ["ClientSecretCredential"]
