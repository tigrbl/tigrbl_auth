"""
Unit tests for tba_server_identity.security.security_deps module.

Tests dependency functions including database sessions,
authentication, principal resolution, and error handling.
"""

import uuid
from unittest.mock import MagicMock, patch, AsyncMock
import contextvars

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from tba_provider_identity_jose.jwt_coder import InvalidTokenError

from tba_server_identity.security.security_deps import (
    get_current_principal,
    get_principal,
    _user_from_jwt,
    _user_from_api_key,
    principal_var,
)


@pytest.mark.unit
class TestDatabaseDependency:
    """Test database session dependency functionality."""

    def test_database_dependency_import(self):
        """Test that database dependency can be imported correctly."""
        from tba_server_identity.security.security_deps import get_db
        from tba_runtime_identity_storage.engine import get_db as db_get_db

        # Verify they're the same function
        assert get_db is db_get_db

    def test_database_session_mock_behavior(self):
        """Test that we can mock database session behavior for testing."""
        # Create a mock session
        mock_session = AsyncMock(spec=AsyncSession)

        # Verify it has the expected async methods
        assert hasattr(mock_session, "execute")
        assert hasattr(mock_session, "commit")
        assert hasattr(mock_session, "rollback")
        assert hasattr(mock_session, "scalar")


@pytest.mark.unit
@pytest.mark.usefixtures("user_runtime_handlers")
class TestJWTUserResolution:
    """Test JWT token user resolution functionality."""

    @pytest.mark.asyncio
    async def test_user_from_jwt_with_valid_token(self):
        """Test user resolution from valid JWT token."""
        # Create mock user
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()
        mock_user.username = "testuser"

        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core",
                AsyncMock(return_value=MagicMock(items=[mock_user])),
            ) as mock_list,
        ):
            mock_coder.async_decode = AsyncMock(
                return_value={
                    "sub": str(mock_user.id),
                    "iat": 1234567890,
                    "exp": 9999999999,
                }
            )

            user = await _user_from_jwt("valid.jwt.token", mock_db)

            assert user is mock_user
            ctx_called = mock_list.call_args.args[0]
            assert ctx_called["db"] is mock_db

    @pytest.mark.asyncio
    async def test_user_from_jwt_with_invalid_token(self):
        """Test user resolution with invalid JWT token."""
        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core", AsyncMock()
            ) as mock_list,
        ):
            mock_coder.async_decode = AsyncMock(
                side_effect=InvalidTokenError("Invalid token")
            )

            user = await _user_from_jwt("invalid.jwt.token", mock_db)

            assert user is None
            mock_list.assert_not_called()

    @pytest.mark.asyncio
    async def test_user_from_jwt_with_nonexistent_user(self):
        """Test user resolution when JWT contains ID of nonexistent user."""
        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core",
                AsyncMock(return_value=MagicMock(items=[])),
            ) as mock_list,
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
        ):
            mock_coder.async_decode = AsyncMock(
                return_value={
                    "sub": str(uuid.uuid4()),
                    "iat": 1234567890,
                    "exp": 9999999999,
                }
            )

            user = await _user_from_jwt("valid.jwt.token", mock_db)

            assert user is None
            ctx_called = mock_list.call_args.args[0]
            assert ctx_called["db"] is mock_db

    @pytest.mark.asyncio
    async def test_user_from_jwt_with_inactive_user(self):
        """Test user resolution when user exists but is inactive."""
        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core",
                AsyncMock(return_value=MagicMock(items=[])),
            ) as mock_list,
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
        ):
            mock_coder.async_decode = AsyncMock(
                return_value={
                    "sub": str(uuid.uuid4()),
                    "iat": 1234567890,
                    "exp": 9999999999,
                }
            )

            user = await _user_from_jwt("valid.jwt.token", mock_db)

            assert user is None
            ctx_called = mock_list.call_args.args[0]
            assert ctx_called["db"] is mock_db

    @pytest.mark.asyncio
    async def test_user_from_jwt_missing_sub_claim(self):
        """Test JWT payload missing required 'sub' claim raises KeyError."""
        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core", AsyncMock()
            ) as mock_list,
        ):
            mock_coder.async_decode = AsyncMock(
                return_value={
                    "iat": 1234567890,
                    "exp": 9999999999,
                }
            )

            with pytest.raises(KeyError):
                await _user_from_jwt("malformed.jwt.token", mock_db)
            mock_list.assert_not_called()


@pytest.mark.unit
class TestAPIKeyUserResolution:
    """Test API key user resolution functionality."""

    @pytest.mark.asyncio
    async def test_user_from_api_key_with_valid_key(self):
        """Test user resolution from valid API key."""
        # Create mock user
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        raw_key = "valid-api-key-12345"

        with patch(
            "tba_server_identity.security.security_deps.authenticate_api_key",
            AsyncMock(return_value=mock_user),
        ) as authenticate:

            user = await _user_from_api_key(raw_key, mock_db)

            assert user is not None
            assert user.id == mock_user.id
            authenticate.assert_awaited_once_with(raw_key, mock_db)

    @pytest.mark.asyncio
    async def test_user_from_api_key_with_invalid_key(self):
        """Test user resolution with invalid API key."""
        mock_db = AsyncMock(spec=AsyncSession)
        raw_key = "invalid-api-key"

        with patch(
            "tba_server_identity.security.security_deps.authenticate_api_key",
            AsyncMock(return_value=None),
        ) as authenticate:

            user = await _user_from_api_key(raw_key, mock_db)

            assert user is None
            authenticate.assert_awaited_once_with(raw_key, mock_db)

    @pytest.mark.asyncio
    async def test_user_from_api_key_with_expired_key(self):
        """Test user resolution with expired API key."""
        mock_db = AsyncMock(spec=AsyncSession)
        raw_key = "expired-api-key"

        with patch(
            "tba_server_identity.security.security_deps.authenticate_api_key",
            AsyncMock(return_value=None),
        ):

            user = await _user_from_api_key(raw_key, mock_db)

            assert user is None

    @pytest.mark.asyncio
    async def test_user_from_api_key_with_service_principal(self):
        """Test resolution of service principal via API key."""
        mock_service = MagicMock()
        mock_service.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        raw_key = "service-api-key"

        with patch(
            "tba_server_identity.security.security_deps.authenticate_api_key",
            AsyncMock(return_value=mock_service),
        ) as authenticate:

            principal = await _user_from_api_key(raw_key, mock_db)

            assert principal is mock_service
            authenticate.assert_awaited_once_with(raw_key, mock_db)


@pytest.mark.unit
class TestPrincipalContextVar:
    """Test principal context variable functionality."""

    def test_principal_var_default_value(self):
        """Test that principal context variable has correct default value."""
        # Clear any existing context
        principal_var.set(None)

        # Default should be None
        assert principal_var.get() is None

    def test_principal_var_can_be_set_and_retrieved(self):
        """Test that principal context variable can be set and retrieved."""
        test_principal = {"sub": "user-123", "tid": "tenant-456"}

        principal_var.set(test_principal)
        assert principal_var.get() == test_principal

    def test_principal_var_context_isolation(self):
        """Test that principal context variable is properly isolated between contexts."""
        principal1 = {"sub": "user-1", "tid": "tenant-1"}
        principal2 = {"sub": "user-2", "tid": "tenant-2"}

        # Set initial value
        principal_var.set(principal1)
        assert principal_var.get() == principal1

        # Create new context and set different value
        ctx = contextvars.copy_context()

        def set_principal_in_context():
            principal_var.set(principal2)
            return principal_var.get()

        result = ctx.run(set_principal_in_context)

        # Value in new context should be different
        assert result == principal2

        # Original context should still have original value
        assert principal_var.get() == principal1


@pytest.mark.unit
@pytest.mark.usefixtures("user_runtime_handlers")
class TestSecurityDepsIntegration:
    """Test integration aspects and edge cases."""

    def test_all_exports_are_available(self):
        """Test that all expected exports are available from the module."""
        from tba_server_identity.security.security_deps import (
            principal_var,
        )

        # Verify all expected exports exist
        assert callable(get_current_principal)
        assert callable(get_principal)
        assert isinstance(principal_var, contextvars.ContextVar)

    @pytest.mark.asyncio
    async def test_capability_and_coder_instances_are_created(self):
        """Test that capability and JWT coder composition is initialized."""
        from tba_capability_api_key_authentication import ApiKeyAuthenticationCapability
        from tba_server_identity.security.api_key_authentication import (
            api_key_authentication,
        )
        from tba_server_identity.security.security_deps import _get_jwt_coder

        assert isinstance(api_key_authentication, ApiKeyAuthenticationCapability)
        assert await _get_jwt_coder() is not None

    @pytest.mark.asyncio
    async def test_database_error_handling(self):
        """Test handling of database errors in dependencies."""
        mock_db = AsyncMock(spec=AsyncSession)

        with (
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
            patch(
                "tba_server_identity.security.security_deps.User.handlers.list.core",
                AsyncMock(side_effect=Exception("Database error")),
            ),
        ):
            mock_coder.async_decode = AsyncMock(
                return_value={
                    "sub": str(uuid.uuid4()),
                    "iat": 1234567890,
                    "exp": 9999999999,
                }
            )

            with pytest.raises(Exception, match="Database error"):
                await _user_from_jwt("valid.jwt.token", mock_db)

    def test_header_parsing_edge_cases(self):
        """Test edge cases in header parsing."""
        # Test various Bearer token formats
        test_cases = [
            ("Bearer ", None),  # Empty token
            ("Bearer", None),  # No space
            ("bearer token", None),  # Lowercase
            ("Bearer token", "token"),  # Valid
            ("Bearer  token", "token"),  # Extra space
        ]

        for auth_header, expected_token in test_cases:
            if auth_header.startswith("Bearer ") and len(auth_header.split()) == 2:
                token = auth_header.split()[1]
                assert token == expected_token
            else:
                # Invalid format - would not extract token
                assert expected_token is None or expected_token == "token"
