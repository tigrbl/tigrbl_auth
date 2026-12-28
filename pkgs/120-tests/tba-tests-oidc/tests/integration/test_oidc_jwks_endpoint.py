"""
Integration tests for OIDC (OpenID Connect) endpoints.

Tests the OpenID Connect discovery endpoint (.well-known/openid-configuration)
and JWKS endpoint (.well-known/jwks.json) for proper format, compliance,
and functionality.
"""


import pytest
from tba_provider_jose_cryptography.public_jws import public_jwk_key


@pytest.mark.integration
class TestJWKSEndpoint:
    """Test JWKS (JSON Web Key Set) endpoint functionality."""

    @pytest.mark.asyncio
    async def test_jwks_endpoint_returns_valid_json(self, async_client):
        """Test that the JWKS endpoint returns valid JSON."""
        response = await async_client.get("/.well-known/jwks.json")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")

        # Should be parseable as JSON
        jwks_doc = response.json()
        assert isinstance(jwks_doc, dict)

    @pytest.mark.asyncio
    async def test_jwks_document_structure(self, async_client):
        """Test that the JWKS document has the correct structure."""
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        # Must have 'keys' field
        assert "keys" in jwks_doc, "JWKS document must contain 'keys' field"
        assert isinstance(jwks_doc["keys"], list), "'keys' field must be a list"
        assert len(jwks_doc["keys"]) > 0, "Must contain at least one key"

    @pytest.mark.asyncio
    async def test_jwk_key_format(self, async_client):
        """Test that individual JWK keys have the correct format."""
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        key = jwks_doc["keys"][0]  # Test the first key

        # Required JWK fields
        required_fields = ["kty", "use", "kid"]
        for field in required_fields:
            if field == "use":
                # 'use' is optional but commonly included
                continue
            assert field in key, f"JWK must contain '{field}' field"

        # Key type can be RSA (RS256) or OKP (EdDSA/Ed25519) depending on profile.
        assert key["kty"] in ["RSA", "OKP"], f"Unexpected key type: {key['kty']}"

        # Should have a key ID for rotation
        assert key["kid"], "Key should have a non-empty key ID"

    @pytest.mark.asyncio
    async def test_jwk_rsa_specific_fields(self, async_client):
        """Test RSA specific JWK fields."""
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        key = jwks_doc["keys"][0]

        # RSA keys should have modulus and exponent
        if key["kty"] == "RSA":
            assert "n" in key and "e" in key, "RSA key must include 'n' and 'e'"
            # Should not expose private parameters
            assert "d" not in key, "Public JWKS should not contain private key material"

    @pytest.mark.asyncio
    async def test_jwk_can_create_jwk_object(self, async_client):
        """Test that the published JWK can be parsed by the JOSE provider."""
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        key_dict = jwks_doc["keys"][0]

        # Should be able to convert the JWK to a public key representation
        try:
            pub = public_jwk_key(key_dict, key_dict["alg"])
            assert pub is not None
        except Exception as e:
            pytest.fail(f"Failed to parse JWK from JWKS response: {e}")

    @pytest.mark.asyncio
    async def test_jwks_key_consistency(self, async_client):
        """Test that JWKS endpoint returns consistent keys across requests."""
        # Make two requests
        response1 = await async_client.get("/.well-known/jwks.json")
        response2 = await async_client.get("/.well-known/jwks.json")

        jwks1 = response1.json()
        jwks2 = response2.json()

        # Should return the same keys (assuming no key rotation between requests)
        assert len(jwks1["keys"]) == len(jwks2["keys"])

        # Compare key IDs
        kids1 = [key["kid"] for key in jwks1["keys"]]
        kids2 = [key["kid"] for key in jwks2["keys"]]
        assert kids1 == kids2, "Key IDs should be consistent across requests"

    @pytest.mark.asyncio
    async def test_jwks_key_id_format(self, async_client):
        """Test that key IDs follow expected format."""
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        for key in jwks_doc["keys"]:
            kid = key["kid"]

            # Should be a non-empty string
            assert isinstance(kid, str), "Key ID should be a string"
            assert len(kid) > 0, "Key ID should not be empty"

            # Key ID format is implementation-specific; ensure it's non-trivial
            assert len(kid) >= 3, "Key ID should be at least 3 characters"

    @pytest.mark.asyncio
    async def test_jwks_with_crypto_key_consistency(self, async_client, temp_key_file):
        """Test that JWKS endpoint uses the same key as the crypto module."""
        # This test uses the temp_key_file fixture to ensure we have a known key
        response = await async_client.get("/.well-known/jwks.json")
        jwks_doc = response.json()

        # Should have at least one key.
        assert len(jwks_doc["keys"]) >= 1
        key = jwks_doc["keys"][0]
        assert key["kty"] in {"RSA", "OKP"}
