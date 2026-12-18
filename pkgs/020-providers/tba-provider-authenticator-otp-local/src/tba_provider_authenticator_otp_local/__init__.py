"""Local OTP authenticator provider."""

from __future__ import annotations

from .otp import Enrollment, OTPProfile, parse_otpauth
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


class OtpLocalAuthenticator(
    AmrEmitterMixin,
    OtpVerifierMixin,
    ChallengeLifecycleMixin,
    CredentialKindMixin,
    ChallengeAuthenticatorBase,
):
    def __init__(self, *, amr_validator=None) -> None:
        self.amr_validator = amr_validator
        super().__init__(
            kind=AuthenticatorKind.OTP_LOCAL,
            factor_class=AuthenticationFactorClass.POSSESSION,
            credential_kind=CredentialKind.MFA_FACTOR,
            amr=("otp",),
            description="Local one-time password authentication.",
        )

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


__all__ = ["OtpLocalAuthenticator", "OTPProfile", "Enrollment", "parse_otpauth"]
