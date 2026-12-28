"""Router dependency contract for the wic-ca backend."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WicCaBackendAppContract:
    mounted_router_packages: tuple[str, ...]


WIC_CA_BACKEND_APP_CONTRACT = WicCaBackendAppContract(
    mounted_router_packages=("tba-router-wic-ca",),
)
