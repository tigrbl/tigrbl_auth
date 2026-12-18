from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef, identifier


@dataclass(frozen=True, kw_only=True)
class OAuthAccessTokenCredential(BoundCredentialBase):
    issuer: str
    client_id: str
    proof: CredentialRef | None = None

    def __post_init__(self):
        super().__post_init__()
        identifier(self.client_id)
        if (
            not self.issuer.startswith("https://")
            or self.binding.constraints.expires_at is None
            or (self.proof and self.proof.namespace != self.binding.target.tenant)
        ):
            raise ValueError("invalid access grant")

    def authorize(self, *, target, scopes, proof, now):
        if (
            target != self.binding.target
            or not set(scopes) <= set(self.binding.constraints.scopes)
            or proof != self.proof
            or now >= self.binding.constraints.expires_at
        ):
            raise PermissionError()
