import re
import time

from tba_contracts_public_key_authentication.authenticator import (
    AuthenticatorStore,
    Interaction,
    ProtectedSigner,
)


class LocalAuthenticatorBase:
    def __init__(
        self,
        *,
        store: AuthenticatorStore,
        signer: ProtectedSigner,
        interaction: Interaction,
        allowed_origins,
        clock=time.time,
    ):
        self.store, self.signer, self.interaction = store, signer, interaction
        self.allowed_origins = frozenset(allowed_origins)
        self.clock = clock

    def check(self, q):
        if (
            not self.clock() < q.expires
            or self.interaction.cancelled()
            or q.origin not in self.allowed_origins
            or q.origin != "https://" + q.rp_id
            or not re.fullmatch("[a-z0-9.-]+", q.rp_id)
            or not 1 <= len(q.user) <= 64
            or len(q.challenge) < 16
        ):
            raise PermissionError("ceremony denied")

    def flags(self, q, operation):
        self.check(q)
        present, verified = self.interaction.confirm(q, operation)
        self.check(q)
        if present is not True or (q.require_verification and verified is not True):
            raise PermissionError("interaction denied")
        return 1 | (4 if verified is True else 0)
