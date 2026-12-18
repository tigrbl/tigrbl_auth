from dataclasses import dataclass

from tba_bases_credential_use import BoundCredentialBase
from tba_contracts_credential_use import CredentialRef, identifier


@dataclass(frozen=True, kw_only=True)
class DatabaseCredential(BoundCredentialBase):
    driver: str
    database: str
    principal: str
    auth: CredentialRef

    def __post_init__(self):
        super().__post_init__()
        for x in (self.driver, self.database, self.principal):
            identifier(x)
        if (
            not self.binding.target.origin.startswith("db://")
            or self.auth.namespace != self.binding.target.tenant
        ):
            raise ValueError("invalid database binding")

    def authorize(self, driver, database, principal, auth):
        if (driver, database, principal, auth) != (
            self.driver,
            self.database,
            self.principal,
            self.auth,
        ):
            raise PermissionError()
