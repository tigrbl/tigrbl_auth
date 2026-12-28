"""Per-test JWT signing keys and coder factory."""


from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tba_provider_identity_jose.jwt_coder import (
    JWTCoder,
)


def _not_revoked(_token: str) -> bool:
    return False


class JwtKeyFixture:
    def setup_method(self):
        """Set up test fixtures for each test method."""
        # Generate a valid Ed25519 key pair for testing
        private_key_obj = Ed25519PrivateKey.generate()
        public_key_obj = private_key_obj.public_key()

        self.test_private_key = private_key_obj.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

        self.test_public_key = public_key_obj.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def create_jwt_coder(self):
        """Create a JWTCoder instance with test keys."""
        return JWTCoder(
            self.test_private_key,
            self.test_public_key,
            revocation_checker=_not_revoked,
        )
