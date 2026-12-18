from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef, identifier


@dataclass(frozen=True, kw_only=True)
class SSHCredential(BoundCredentialBase):
    user: str
    trust: CredentialRef
    signer: CredentialRef

    def __post_init__(self):
        super().__post_init__()
        identifier(self.user)
        if not self.binding.target.origin.startswith("ssh://") or any(
            x.namespace != self.binding.target.tenant for x in (self.trust, self.signer)
        ):
            raise ValueError("invalid SSH binding")

    def authorize(self, user, origin, trust, signer):
        if (user, origin, trust, signer) != (
            self.user,
            self.binding.target.origin,
            self.trust,
            self.signer,
        ):
            raise PermissionError()
