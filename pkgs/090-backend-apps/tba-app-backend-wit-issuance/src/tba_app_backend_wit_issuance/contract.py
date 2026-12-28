"""Router dependency contract for the wit-issuance backend."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WitIssuanceBackendAppContract:
    mounted_router_packages: tuple[str, ...]


WIT_ISSUANCE_BACKEND_APP_CONTRACT = WitIssuanceBackendAppContract(
    mounted_router_packages=("tba-router-wit-issuance",),
)
