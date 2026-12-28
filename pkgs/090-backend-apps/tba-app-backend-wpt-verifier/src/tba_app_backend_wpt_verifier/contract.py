"""Router dependency contract for the wpt-verifier backend."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WptVerifierBackendAppContract:
    mounted_router_packages: tuple[str, ...]


WPT_VERIFIER_BACKEND_APP_CONTRACT = WptVerifierBackendAppContract(
    mounted_router_packages=("tba-router-wpt-verification",),
)
