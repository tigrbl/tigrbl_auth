"""Local recovery code authenticator provider."""

from __future__ import annotations

from tba_bases_authenticator import (
    AuthenticatorBase,
    CredentialKindMixin,
    RecoveryCodeVerifierMixin,
)
from tba_contracts_identity.authenticators import (
    AuthenticationFactorClass,
    AuthenticatorKind,
)
from tba_contracts_identity.credentials import CredentialKind


class RecoveryCodeLocalAuthenticator(
    RecoveryCodeVerifierMixin, CredentialKindMixin, AuthenticatorBase
):
    def verify_recovery_code(self, code, expected):
        if (
            not self._verify
            or not self._consume
            or not self._attempt
            or self._attempt(expected) is not True
        ):
            return False
        member = self._verify(code, expected)
        return (
            member is not None
            and member in expected.members
            and self._consume(expected.binding.reference, member) is True
        )

    async def authenticate(self, request):
        from tba_contracts_identity.authenticators import (
            AuthenticationResult,
            AuthenticationStatus,
        )

        expected = (
            self._resolve(request)
            if self._resolve and request.tenant_id and request.credential_id
            else None
        )
        accepted = expected is not None and self.verify_recovery_code(
            request.presented_secret, expected
        )
        return AuthenticationResult(
            AuthenticationStatus.SUCCEEDED if accepted else AuthenticationStatus.FAILED
        )

    def __init__(
        self, *, verify=None, consume=None, reserve_attempt=None, resolve_set=None
    ) -> None:
        self._resolve = resolve_set
        self._verify, self._consume, self._attempt = verify, consume, reserve_attempt
        super().__init__(
            kind=AuthenticatorKind.RECOVERY_CODE_LOCAL,
            factor_class=AuthenticationFactorClass.KNOWLEDGE,
            credential_kind=CredentialKind.RECOVERY_CODE,
            description="Local one-time recovery code authentication.",
        )


__all__ = ["RecoveryCodeLocalAuthenticator"]
