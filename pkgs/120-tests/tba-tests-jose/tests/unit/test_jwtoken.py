"""Unit tests for ``tba_auth.jwtoken`` module."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tba_auth.jwtoken import (
    JWTCoder,
    InvalidTokenError,
)


from tba_tests_identity.jwt_keys import (
    JwtKeyFixture,
    _not_revoked,
)


@pytest.mark.unit
class TestJWTCoder(JwtKeyFixture):
    """Test JWTCoder class for JWT token operations."""

    def test_jwt_coder_initialization(self):
        """JWTCoder can sign and decode using provided keys."""
        coder = self.create_jwt_coder()

        token = coder.sign(sub="a", tid="t")
        payload = coder.decode(token)

        assert payload["sub"] == "a"
        assert payload["tid"] == "t"

    def test_default_factory_method(self):
        """JWTCoder.default() returns a working instance."""
        coder = JWTCoder.default(revocation_checker=_not_revoked)

        token = coder.sign(sub="a", tid="t")
        payload = coder.decode(token)

        assert payload["sub"] == "a"
        assert payload["tid"] == "t"

    def test_decode_requires_explicit_revocation_checker(self):
        coder = JWTCoder(self.test_private_key, self.test_public_key)
        token = coder.sign(sub="a", tid="t")

        with pytest.raises(RuntimeError, match="revocation checker is required"):
            coder.decode(token)

    def test_decode_rejects_token_reported_revoked(self):
        coder = JWTCoder(
            self.test_private_key,
            self.test_public_key,
            revocation_checker=lambda _token: True,
        )
        token = coder.sign(sub="a", tid="t")

        with pytest.raises(InvalidTokenError, match="token revoked"):
            coder.decode(token)

    def test_sign_token_with_required_claims(self):
        """Test signing a token with required claims."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        token = coder.sign(sub=sub, tid=tid)

        # Verify it's a valid token string
        assert isinstance(token, str)
        assert len(token) > 50  # JWT tokens are typically much longer

        # Decode and verify payload
        payload = coder.decode(token)
        assert payload["sub"] == sub
        assert payload["tid"] == tid
        assert payload["typ"] == "access"  # Default type
        assert "iat" in payload
        assert "exp" in payload

    def test_sign_token_with_custom_claims(self):
        """Test signing a token with custom claims."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        custom_claims = {
            "scopes": ["read", "write"],
            "role": "admin",
            "custom_field": "test_value",
        }

        token = coder.sign(sub=sub, tid=tid, **custom_claims)
        payload = coder.decode(token)

        # Verify required claims
        assert payload["sub"] == sub
        assert payload["tid"] == tid

        # Verify custom claims
        assert payload["scopes"] == ["read", "write"]
        assert payload["role"] == "admin"
        assert payload["custom_field"] == "test_value"

    def test_sign_token_with_custom_ttl(self):
        """Test signing a token with custom TTL."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        custom_ttl = timedelta(minutes=30)

        before_signing = datetime.now(timezone.utc) - timedelta(
            seconds=1
        )  # More lenient
        token = coder.sign(sub=sub, tid=tid, ttl=custom_ttl)
        after_signing = datetime.now(timezone.utc) + timedelta(
            seconds=1
        )  # More lenient

        payload = coder.decode(token)
        exp_time = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        iat_time = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)

        # Verify the token expires in approximately 30 minutes
        actual_ttl = exp_time - iat_time
        assert abs(actual_ttl - custom_ttl) < timedelta(seconds=5)

        # Verify issued time is reasonable (more lenient timing)
        assert before_signing <= iat_time <= after_signing

    def test_sign_token_with_custom_type(self):
        """Test signing a token with custom type."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        token = coder.sign(sub=sub, tid=tid, typ="refresh")
        payload = coder.decode(token)

        assert payload["typ"] == "refresh"

    def test_sign_pair_returns_access_and_refresh(self):
        """Test sign_pair returns both access and refresh tokens."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        access_token, refresh_token = coder.sign_pair(sub=sub, tid=tid)

        # Verify both are valid tokens
        assert isinstance(access_token, str)
        assert isinstance(refresh_token, str)
        assert access_token != refresh_token

        # Decode and verify access token
        access_payload = coder.decode(access_token)
        assert access_payload["sub"] == sub
        assert access_payload["tid"] == tid
        assert access_payload["typ"] == "access"

        # Decode and verify refresh token
        refresh_payload = coder.decode(refresh_token)
        assert refresh_payload["sub"] == sub
        assert refresh_payload["tid"] == tid
        assert refresh_payload["typ"] == "refresh"

    def test_sign_pair_with_extra_claims(self):
        """Test sign_pair with additional claims."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        extra_claims = {"role": "admin", "scopes": ["read", "write"]}

        access_token, refresh_token = coder.sign_pair(sub=sub, tid=tid, **extra_claims)

        # Verify extra claims are in both tokens
        access_payload = coder.decode(access_token)
        refresh_payload = coder.decode(refresh_token)

        for claim, value in extra_claims.items():
            assert access_payload[claim] == value
            assert refresh_payload[claim] == value

    def test_decode_valid_token(self):
        """Test decoding a valid token."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        token = coder.sign(sub=sub, tid=tid)

        payload = coder.decode(token)

        assert payload["sub"] == sub
        assert payload["tid"] == tid
        assert "iat" in payload
        assert "exp" in payload

    def test_decode_expired_token(self):
        """Test decoding an expired token raises error."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        # Create token with very short TTL
        token = coder.sign(sub=sub, tid=tid, ttl=timedelta(seconds=-1))

        # Should raise InvalidTokenError when trying to decode expired token
        with pytest.raises(InvalidTokenError):
            coder.decode(token)

    def test_decode_expired_token_with_verification_disabled(self):
        """Test decoding expired token with expiration verification disabled."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        # Create token with very short TTL
        token = coder.sign(sub=sub, tid=tid, ttl=timedelta(seconds=-1))

        # Should succeed when expiration verification is disabled
        payload = coder.decode(token, verify_exp=False)
        assert payload["sub"] == sub
        assert payload["tid"] == tid

    def test_decode_invalid_signature(self):
        """Test decoding a token with invalid signature."""
        coder = self.create_jwt_coder()

        # Create a different coder with different keys
        different_private_key_obj = Ed25519PrivateKey.generate()
        different_public_key_obj = different_private_key_obj.public_key()

        different_private_key = different_private_key_obj.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

        different_public_key = different_public_key_obj.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

        different_coder = JWTCoder(
            different_private_key,
            different_public_key,
            revocation_checker=_not_revoked,
        )

        sub = str(uuid4())
        tid = str(uuid4())
        token = different_coder.sign(sub=sub, tid=tid)

        # Should raise InvalidTokenError when verifying with wrong key
        with pytest.raises(InvalidTokenError):
            coder.decode(token)

    def test_decode_malformed_token(self):
        """Test decoding a malformed token."""
        coder = self.create_jwt_coder()

        malformed_tokens = [
            "not.a.jwt",
            "invalid-token",
            "",
            "a.b",  # Too few parts
            "a.b.c.d",  # Too many parts
        ]

        for malformed_token in malformed_tokens:
            with pytest.raises(InvalidTokenError):
                coder.decode(malformed_token)
