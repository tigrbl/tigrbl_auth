from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import identifier


@dataclass(frozen=True, kw_only=True)
class OAuthRefreshTokenCredential(BoundCredentialBase):
    issuer: str
    client_id: str
    grant_id: str

    def __post_init__(self):
        super().__post_init__()
        identifier(self.client_id)
        identifier(self.grant_id)
        if not self.issuer.startswith("https://"):
            raise ValueError("invalid issuer")

    def successor(self):
        from dataclasses import replace

        ref = self.binding.reference
        return replace(
            self,
            binding=replace(
                self.binding, reference=replace(ref, revision=ref.revision + 1)
            ),
        )
