from dataclasses import dataclass, field

from tba_bases_authentication_credential import CredentialBase
from tba_contracts_identity.credentials import CredentialKind
from tba_primitives_identity import new_model_id


@dataclass(frozen=True, slots=True, kw_only=True)
class ApiKeyCredential(CredentialBase):
    def bind(self, *, reference, target, constraints, placement):
        if not target.origin.startswith("https://") or not (
            placement in ("authorization", "x-api-key")
            and placement in constraints.scopes
        ):
            raise PermissionError("credential policy mismatch")
        return self.project(reference=reference, target=target, constraints=constraints)

    id: str = field(default_factory=new_model_id)
    kind: CredentialKind = field(default=CredentialKind.API_KEY, init=False)


__all__ = ["ApiKeyCredential"]
