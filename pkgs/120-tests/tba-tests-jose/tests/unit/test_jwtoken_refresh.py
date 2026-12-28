"""Unit tests for ``tba_auth.jwtoken`` module."""

import base64
import json
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tba_auth.jwtoken import (
    JWTCoder,
    InvalidTokenError,
    _ACCESS_TTL,
    _ALG,
    _REFRESH_TTL,
)


from tba_tests_identity.jwt_keys import (
    JwtKeyFixture,
    _not_revoked,
)


@pytest.mark.unit
class TestJWTCoder(JwtKeyFixture):
    """Test JWTCoder class for JWT token operations."""

    def test_refresh_token_flow(self):
        """Test complete refresh token flow."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        extra_claims = {"role": "user", "scopes": ["read"]}

        # Create initial token pair
        original_access, original_refresh = coder.sign_pair(
            sub=sub, tid=tid, **extra_claims
        )

        # Add a longer delay to ensure different timestamps
        time.sleep(1.1)  # Ensure at least 1 second difference

        # Use refresh token to get new token pair
        new_access, new_refresh = coder.refresh(original_refresh)

        # Verify new tokens are different from original
        assert new_access != original_access
        assert new_refresh != original_refresh

        # Verify new tokens have same claims (except iat/exp)
        new_access_payload = coder.decode(new_access)
        new_refresh_payload = coder.decode(new_refresh)

        assert new_access_payload["sub"] == sub
        assert new_access_payload["tid"] == tid
        assert new_access_payload["role"] == "user"
        assert new_access_payload["scopes"] == ["read"]

        assert new_refresh_payload["sub"] == sub
        assert new_refresh_payload["tid"] == tid
        assert new_refresh_payload["role"] == "user"
        assert new_refresh_payload["scopes"] == ["read"]

    def test_refresh_with_invalid_token(self):
        """Test refresh with invalid token raises error."""
        coder = self.create_jwt_coder()

        invalid_tokens = [
            "invalid-token",
            "not.a.jwt.token",
            "",
        ]

        for invalid_token in invalid_tokens:
            with pytest.raises(InvalidTokenError):
                coder.refresh(invalid_token)

    def test_refresh_with_access_token(self):
        """Test refresh with access token (should fail)."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        # Create access token (not refresh token)
        access_token = coder.sign(sub=sub, tid=tid, typ="access")

        # Should raise error when trying to refresh with access token
        with pytest.raises(ValueError, match="token is not a refresh token"):
            coder.refresh(access_token)

    def test_refresh_with_expired_token(self):
        """Test refresh with expired refresh token."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        # Create expired refresh token
        expired_refresh = coder.sign(
            sub=sub, tid=tid, typ="refresh", ttl=timedelta(seconds=-1)
        )

        # Should raise error when trying to refresh with expired token
        with pytest.raises(InvalidTokenError):
            coder.refresh(expired_refresh)

    def test_token_expiration_times(self):
        """Test that token expiration times match expected TTLs."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())

        before_signing = datetime.now(timezone.utc) - timedelta(
            seconds=1
        )  # More lenient
        access_token, refresh_token = coder.sign_pair(sub=sub, tid=tid)
        after_signing = datetime.now(timezone.utc) + timedelta(
            seconds=1
        )  # More lenient

        access_payload = coder.decode(access_token)
        refresh_payload = coder.decode(refresh_token)

        access_exp = datetime.fromtimestamp(access_payload["exp"], tz=timezone.utc)
        refresh_exp = datetime.fromtimestamp(refresh_payload["exp"], tz=timezone.utc)

        access_iat = datetime.fromtimestamp(access_payload["iat"], tz=timezone.utc)
        refresh_iat = datetime.fromtimestamp(refresh_payload["iat"], tz=timezone.utc)

        # Verify access token TTL (should be ~60 minutes)
        access_ttl = access_exp - access_iat
        assert abs(access_ttl - _ACCESS_TTL) < timedelta(seconds=5)

        # Verify refresh token TTL (should be ~7 days)
        refresh_ttl = refresh_exp - refresh_iat
        assert abs(refresh_ttl - _REFRESH_TTL) < timedelta(seconds=5)

        # Verify issued times are reasonable (more lenient timing)
        assert before_signing <= access_iat <= after_signing
        assert before_signing <= refresh_iat <= after_signing

    def test_algorithm_consistency(self):
        """Test that tokens use the expected algorithm."""
        coder = self.create_jwt_coder()

        sub = str(uuid4())
        tid = str(uuid4())
        token = coder.sign(sub=sub, tid=tid)

        # Decode header to check algorithm without PyJWT.  The JWT segment may
        # omit padding so we add it back before decoding to avoid "incorrect
        # padding" errors on tokens whose header length is not divisible by 4.
        header_b64 = token.split(".")[0]
        padding = "=" * (-len(header_b64) % 4)
        header = json.loads(base64.urlsafe_b64decode(header_b64 + padding).decode())
        assert header["alg"] == _ALG  # Should be "EdDSA"

    def test_multiple_coders_independence(self):
        """Test that multiple JWTCoder instances work independently."""
        # Create two different coders with different keys
        coder1 = self.create_jwt_coder()

        # Generate different keys for second coder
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

        coder2 = JWTCoder(
            different_private_key,
            different_public_key,
            revocation_checker=_not_revoked,
        )

        sub = str(uuid4())
        tid = str(uuid4())

        # Create tokens with each coder
        token1 = coder1.sign(sub=sub, tid=tid)
        token2 = coder2.sign(sub=sub, tid=tid)

        # Each coder should only be able to decode its own tokens
        payload1 = coder1.decode(token1)
        payload2 = coder2.decode(token2)

        assert payload1["sub"] == sub
        assert payload2["sub"] == sub

        # Cross-verification should fail
        with pytest.raises(InvalidTokenError):
            coder1.decode(token2)

        with pytest.raises(InvalidTokenError):
            coder2.decode(token1)


@pytest.mark.unit
class TestJWTCoderWithRealKeys:
    """Test JWTCoder with real key generation from crypto module."""

    def test_default_coder_with_temp_keys(self, temp_key_file):
        """Test JWTCoder.default() with temporary key file."""
        # This will use the temp_key_file fixture which creates a key
        coder = JWTCoder.default(revocation_checker=_not_revoked)

        sub = str(uuid4())
        tid = str(uuid4())

        # Should be able to sign and decode tokens
        token = coder.sign(sub=sub, tid=tid)
        payload = coder.decode(token)

        assert payload["sub"] == sub
        assert payload["tid"] == tid

    def test_sign_pair_with_real_keys(self, temp_key_file):
        """Test token pair generation with real keys."""
        coder = JWTCoder.default(revocation_checker=_not_revoked)

        sub = str(uuid4())
        tid = str(uuid4())

        access_token, refresh_token = coder.sign_pair(sub=sub, tid=tid)

        # Both tokens should be decodable
        access_payload = coder.decode(access_token)
        refresh_payload = coder.decode(refresh_token)

        assert access_payload["sub"] == sub
        assert refresh_payload["sub"] == sub
        assert access_payload["typ"] == "access"
        assert refresh_payload["typ"] == "refresh"

    def test_refresh_flow_with_real_keys(self, temp_key_file):
        """Test complete refresh flow with real keys."""
        coder = JWTCoder.default(revocation_checker=_not_revoked)

        sub = str(uuid4())
        tid = str(uuid4())

        # Create initial tokens
        original_access, original_refresh = coder.sign_pair(sub=sub, tid=tid)

        # Add a longer delay to ensure different timestamps
        time.sleep(1.1)  # Ensure at least 1 second difference

        # Refresh to get new tokens
        new_access, new_refresh = coder.refresh(original_refresh)

        # All tokens should be valid and different
        assert new_access != original_access
        assert new_refresh != original_refresh

        new_access_payload = coder.decode(new_access)
        new_refresh_payload = coder.decode(new_refresh)

        assert new_access_payload["sub"] == sub
        assert new_refresh_payload["sub"] == sub


@pytest.mark.unit
class TestJWTConstants:
    """Test JWT module constants and configuration."""

    def test_algorithm_constant(self):
        """Test that the algorithm constant is correct."""
        assert _ALG == "EdDSA"

    def test_ttl_constants(self):
        """Test that TTL constants have expected values."""
        assert _ACCESS_TTL == timedelta(minutes=60)
        assert _REFRESH_TTL == timedelta(days=7)

        # Verify they're reasonable values
        assert _ACCESS_TTL.total_seconds() == 3600  # 1 hour
        assert _REFRESH_TTL.total_seconds() == 604800  # 7 days

    def test_access_token_shorter_than_refresh(self):
        """Test that access token TTL is shorter than refresh token TTL."""
        assert _ACCESS_TTL < _REFRESH_TTL
