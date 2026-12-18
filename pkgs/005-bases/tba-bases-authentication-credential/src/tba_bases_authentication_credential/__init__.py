"""Protocol-neutral authentication-credential bases."""

from tba_contracts_identity.credentials import Credential


class CredentialBase(Credential):
    """Base for concrete authentication credential variants."""

    def project(self, *, reference, target, constraints):
        from tba_contracts_identity.bindings import CredentialBinding

        if (
            self.id != reference.id
            or self.version != reference.revision
            or self.status.value != "active"
        ):
            raise PermissionError("inactive or mismatched credential")
        return CredentialBinding(reference, target, constraints)


__all__ = ["CredentialBase"]
