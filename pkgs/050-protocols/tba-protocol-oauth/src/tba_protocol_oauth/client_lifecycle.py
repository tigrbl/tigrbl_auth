"""State changes are committed by the grant owner's atomic compare-and-swap."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ClientRegistration:
    issuer: str
    client_id: str

    def validate(self, token):
        if (self.issuer, self.client_id) != (token.issuer, token.client_id):
            raise PermissionError()

    def access(self, token, **context):
        self.validate(token)
        token.authorize(**context)

    def rotate(self, token, *, commit, now):
        self.validate(token)
        expiry = token.binding.constraints.expires_at
        if expiry is not None and expiry <= now:
            raise PermissionError()
        successor = token.successor()
        if commit(token, successor) is not True:
            raise PermissionError()
        return successor

    def revoke(self, token, *, commit):
        self.validate(token)
        if commit(token, None) is not True:
            raise PermissionError()
