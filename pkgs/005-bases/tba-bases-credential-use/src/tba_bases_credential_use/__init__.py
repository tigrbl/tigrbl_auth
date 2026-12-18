from dataclasses import dataclass

from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialRef,
    CredentialUseRequest,
)


@dataclass(frozen=True, kw_only=True)
class BoundCredentialBase:
    binding: CredentialBinding

    def __post_init__(self):
        if not isinstance(self.binding, CredentialBinding):
            raise TypeError("missing binding")

    def check(self, request: CredentialUseRequest, *, current: CredentialRef, now: int):
        policy = self.binding.constraints
        if (
            request.binding != self.binding
            or current != self.binding.reference
            or request.action != policy.purpose
            or (policy.expires_at is not None and now >= policy.expires_at)
        ):
            raise PermissionError("binding refused")
