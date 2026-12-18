"""Local OTP authenticator provider."""

from __future__ import annotations

from tba_bases_authenticator import (
    AmrEmitterMixin,
    ChallengeAuthenticatorBase,
    ChallengeLifecycleMixin,
    CredentialKindMixin,
    OtpVerifierMixin,
)
from tba_contracts_identity.authenticators import (
    AuthenticationFactorClass,
    AuthenticatorKind,
)
from tba_contracts_identity.credentials import CredentialKind

from .otp import Enrollment, OTPProfile, parse_otpauth


class OtpLocalAuthenticator(
    AmrEmitterMixin,
    OtpVerifierMixin,
    ChallengeLifecycleMixin,
    CredentialKindMixin,
    ChallengeAuthenticatorBase,
):
    async def authenticate(self, request):
        """Resolve trusted policy by tenant, origin, credential and revision in the host."""
        from tba_contracts_identity.authenticators import (
            AuthenticationResult,
            AuthenticationStatus,
        )

        if (
            not self._resolve_factor
            or not request.credential_id
            or not request.tenant_id
        ):
            return AuthenticationResult(AuthenticationStatus.FAILED)
        factor = self._resolve_factor(request)
        if factor is None or not self.accept(request.presented_secret, **factor):
            return AuthenticationResult(AuthenticationStatus.FAILED)
        return AuthenticationResult(AuthenticationStatus.SUCCEEDED)

    def __init__(self, *, amr_validator=None, resolve_factor=None) -> None:
        self._resolve_factor = resolve_factor
        self.amr_validator = amr_validator
        super().__init__(
            kind=AuthenticatorKind.OTP_LOCAL,
            factor_class=AuthenticationFactorClass.POSSESSION,
            credential_kind=CredentialKind.MFA_FACTOR,
            amr=("otp",),
            description="Local one-time password authentication.",
        )

    def accept(self, code, secret, *, reserve_attempt, consume, **context):
        """Both callbacks must commit atomically in the factor owner's store."""
        if not callable(consume) or reserve_attempt() is not True:
            return False
        return self.verify_otp(code, secret, context=dict(context, consume=consume))

    def verify_otp(self, code, secret, *, context=None):
        """Consume once using the caller's atomic per-credential replay guard."""
        if not context:
            return False
        profile = context.get("profile")
        consume = context.get("consume")
        position = context.get("position")
        if not isinstance(profile, OTPProfile) or not callable(consume):
            return False
        try:
            matched = profile.matches(code, secret, position)
        except (TypeError, ValueError):
            return False
        if not matched:
            return False
        return consume(profile.factor(position)) is True


__all__ = ["Enrollment", "OTPProfile", "OtpLocalAuthenticator", "parse_otpauth"]
