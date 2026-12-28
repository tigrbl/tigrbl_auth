"""Tests for RFC 8693: OAuth 2.0 Token Exchange.

See RFC 8693: https://www.rfc-editor.org/rfc/rfc8693
"""

from unittest.mock import patch, MagicMock

import pytest

from tba_protocol_oauth.standards.token_exchange import (
    TokenType,
    TokenExchangeRequest,
    TokenExchangeResponse,
    exchange_token,
    makeImpersonationToken,
    makeDelegationToken,
    TOKEN_EXCHANGE_GRANT_TYPE,
)
from tba_runtime_identity.settings import settings
from tba_protocol_oauth.standards.json_web_token import encode_jwt
import time

pytestmark = pytest.mark.usefixtures("enable_rfc8693")


@pytest.mark.unit
def test_exchange_token():
    """RFC 8693: Perform token exchange."""
    # Create subject token
    subject_jwt = encode_jwt(
        sub="user123",
        tid="tenant-1",
        scope="read write",
        exp=int(time.time()) + 3600,
    )

    request = TokenExchangeRequest(
        grant_type=TOKEN_EXCHANGE_GRANT_TYPE,
        subject_token=subject_jwt,
        subject_token_type=TokenType.ACCESS_TOKEN.value,
        audience="https://api.example.com",
        scope="read",  # Narrower scope
    )

    with patch("tba_protocol_oauth.standards._rfc8693.runtime.JWTCoder") as mock_jwt_coder:
        mock_instance = MagicMock()
        mock_jwt_coder.default.return_value = mock_instance
        mock_instance.sign.return_value = "new-access-token-xyz"

        response = exchange_token(request, issuer="https://token-exchange.example.com")

        assert response.access_token == "new-access-token-xyz"
        assert response.token_type == "Bearer"
        assert response.scope == "read"
        assert response.expires_in == 3600

        # Verify JWT coder was called correctly
        mock_instance.sign.assert_called_once()
        call_args = mock_instance.sign.call_args
        assert call_args[1]["sub"] == "user123"
        assert call_args[1]["tid"] == "tenant-1"
        assert call_args[1]["scopes"] == ["read"]


@pytest.mark.unit
def test_exchange_token_with_actor():
    """RFC 8693: Token exchange with actor token."""
    subject_jwt = encode_jwt(sub="user123", tid="tenant-1", exp=int(time.time()) + 3600)
    actor_jwt = encode_jwt(sub="admin456", tid="tenant-1", exp=int(time.time()) + 3600)

    request = TokenExchangeRequest(
        grant_type=TOKEN_EXCHANGE_GRANT_TYPE,
        subject_token=subject_jwt,
        subject_token_type=TokenType.ACCESS_TOKEN.value,
        actor_token=actor_jwt,
        actor_token_type=TokenType.ACCESS_TOKEN.value,
    )

    with patch("tba_protocol_oauth.standards._rfc8693.runtime.JWTCoder") as mock_jwt_coder:
        mock_instance = MagicMock()
        mock_jwt_coder.default.return_value = mock_instance
        mock_instance.sign.return_value = "impersonation-token"

        response = exchange_token(request, issuer="https://auth.example.com")

        assert response.access_token == "impersonation-token"


@pytest.mark.unit
def test_make_impersonation_token():
    """RFC 8693: Create impersonation token."""
    subject_jwt = encode_jwt(sub="user123", tid="tenant-1", exp=int(time.time()) + 3600)
    actor_jwt = encode_jwt(sub="admin456", tid="tenant-1", exp=int(time.time()) + 3600)

    with patch("tba_protocol_oauth.standards._rfc8693.endpoint.exchange_token") as mock_exchange:
        mock_response = TokenExchangeResponse(access_token="impersonation-token")
        mock_exchange.return_value = mock_response

        response = makeImpersonationToken(
            subject_token=subject_jwt,
            actor_token=actor_jwt,
            audience="https://api.example.com",
            scope="read",
        )

        assert response.access_token == "impersonation-token"

        # Verify exchange_token was called with correct parameters
        mock_exchange.assert_called_once()
        call_args = mock_exchange.call_args[0][0]  # First positional arg (request)
        assert call_args.subject_token == subject_jwt
        assert call_args.actor_token == actor_jwt
        assert call_args.audience == "https://api.example.com"
        assert call_args.scope == "read"


@pytest.mark.unit
def test_make_delegation_token():
    """RFC 8693: Create delegation token."""
    subject_jwt = encode_jwt(
        sub="user123",
        tid="tenant-1",
        scope="read write admin",
        exp=int(time.time()) + 3600,
    )

    with patch("tba_protocol_oauth.standards._rfc8693.endpoint.exchange_token") as mock_exchange:
        mock_response = TokenExchangeResponse(
            access_token="delegation-token", scope="read"
        )
        mock_exchange.return_value = mock_response

        response = makeDelegationToken(
            subject_token=subject_jwt,
            audience="https://api.example.com",
            scope="read",  # Narrower scope for delegation
        )

        assert response.access_token == "delegation-token"
        assert response.scope == "read"

        # Verify no actor token was used
        call_args = mock_exchange.call_args[0][0]
        assert call_args.actor_token is None
        assert call_args.scope == "read"


@pytest.mark.unit
def test_exchange_token_disabled():
    """RFC 8693: exchange_token should honor feature flag."""
    subject_jwt = encode_jwt(sub="user123", tid="tenant-1", exp=int(time.time()) + 3600)
    request = TokenExchangeRequest(
        grant_type=TOKEN_EXCHANGE_GRANT_TYPE,
        subject_token=subject_jwt,
        subject_token_type=TokenType.ACCESS_TOKEN.value,
    )

    with patch.object(settings, "enable_rfc8693", False):
        with pytest.raises(RuntimeError, match="RFC 8693 support disabled"):
            exchange_token(request, issuer="https://auth.example.com")


@pytest.mark.unit
def test_make_impersonation_token_disabled():
    """RFC 8693: makeImpersonationToken should honor feature flag."""
    subject_jwt = encode_jwt(sub="user123", tid="tenant-1", exp=int(time.time()) + 3600)
    actor_jwt = encode_jwt(sub="admin456", tid="tenant-1", exp=int(time.time()) + 3600)

    with patch.object(settings, "enable_rfc8693", False):
        with pytest.raises(RuntimeError, match="RFC 8693 support disabled"):
            makeImpersonationToken(
                subject_token=subject_jwt,
                actor_token=actor_jwt,
            )


@pytest.mark.unit
def test_make_delegation_token_disabled():
    """RFC 8693: makeDelegationToken should honor feature flag."""
    subject_jwt = encode_jwt(sub="user123", tid="tenant-1", exp=int(time.time()) + 3600)

    with patch.object(settings, "enable_rfc8693", False):
        with pytest.raises(RuntimeError, match="RFC 8693 support disabled"):
            makeDelegationToken(subject_token=subject_jwt)
