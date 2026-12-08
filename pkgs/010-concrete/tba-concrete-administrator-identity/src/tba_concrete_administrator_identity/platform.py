"""An enrollment scoped to one product instance."""

from dataclasses import dataclass

from tba_contracts_identity.scoped_identities import IdentityStatus


@dataclass(frozen=True, slots=True)
class PlatformAdministratorIdentity:
    id: str
    platform_instance_id: str
    principal_id: str
    status: IdentityStatus
