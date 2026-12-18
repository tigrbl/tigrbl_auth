from dataclasses import dataclass, field

from tba_bases_authentication_credential import CredentialBase
from tba_contracts_identity.credentials import CredentialKind
from tba_primitives_identity import new_model_id


@dataclass(frozen=True, slots=True, kw_only=True)
class PasswordCredential(CredentialBase):
    def bind(self, *, reference, target, constraints, account, realm=None):
        if not target.origin.startswith("https://") or not (
            account == self.principal_id
            and (realm is None or realm in constraints.scopes)
        ):
            raise PermissionError("credential policy mismatch")
        return self.project(reference=reference, target=target, constraints=constraints)

    id: str = field(default_factory=new_model_id)
    kind: CredentialKind = field(default=CredentialKind.PASSWORD, init=False)


__all__ = ["PasswordCredential"]
