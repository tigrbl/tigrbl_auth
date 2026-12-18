from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef, identifier


@dataclass(frozen=True, kw_only=True)
class SSHCertificateCredential(BoundCredentialBase):
    principals: tuple[str, ...]
    authority: CredentialRef
    signer: CredentialRef
    valid_from: int
    valid_until: int

    def __post_init__(self):
        super().__post_init__()
        if (
            not self.binding.target.origin.startswith("ssh://")
            or not self.principals
            or not 0 <= self.valid_from < self.valid_until
            or any(
                x.namespace != self.binding.target.tenant
                for x in (self.signer, self.authority)
            )
        ):
            raise ValueError("invalid certificate")
        for p in self.principals:
            identifier(p)

    def authorize(self, principal, authority, signer, now):
        if (
            principal not in self.principals
            or authority != self.authority
            or signer != self.signer
            or not self.valid_from <= now < self.valid_until
        ):
            raise PermissionError()
