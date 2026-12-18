from dataclasses import dataclass, field

from tba_bases_authentication_credential import CredentialBase
from tba_contracts_identity.credentials import CredentialKind
from tba_primitives_identity import new_model_id


@dataclass(frozen=True, slots=True, kw_only=True)
class MfaCredential(CredentialBase):
    def bind_otp(self, *, reference, target, constraints, profile, seed):
        from tba_concrete_totp import OTPProfile

        if not isinstance(profile, OTPProfile) or seed.namespace != target.tenant:
            raise ValueError("invalid factor")
        return (
            self.project(reference=reference, target=target, constraints=constraints),
            profile,
            seed,
        )

    id: str = field(default_factory=new_model_id)
    kind: CredentialKind = field(default=CredentialKind.MFA_FACTOR, init=False)


__all__ = ["MfaCredential"]
