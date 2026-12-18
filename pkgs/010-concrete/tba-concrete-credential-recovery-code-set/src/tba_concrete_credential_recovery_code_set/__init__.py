from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef


@dataclass(frozen=True, kw_only=True)
class RecoveryCodeSetCredential(BoundCredentialBase):
    members: tuple[CredentialRef, ...]

    def __post_init__(self):
        super().__post_init__()
        ref = self.binding.reference
        if (
            not isinstance(self.members, tuple)
            or not self.members
            or len(set(self.members)) != len(self.members)
            or any(
                x.namespace != ref.namespace
                or x.revision != ref.revision
                or x.id == ref.id
                for x in self.members
            )
        ):
            raise ValueError("invalid recovery generation")
