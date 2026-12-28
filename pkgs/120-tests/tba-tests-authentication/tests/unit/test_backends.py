"""
Unit tests for credential authentication backends.

Tests authentication backends for password and API key authentication.
"""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from tba_credentials.backends import AuthError, PasswordBackend, ApiKeyBackend
from tba_provider_identity_jose.key_management import hash_pw
from tba_storage_core.tables import (
    User,
)


@pytest.mark.unit
class TestAuthError:
    """Test AuthError exception class."""

    def test_auth_error_default_message(self):
        """Test AuthError with default message."""
        error = AuthError()
        assert str(error) == "authentication failed"
        assert error.reason == "authentication failed"

    def test_auth_error_custom_message(self):
        """Test AuthError with custom message."""
        custom_message = "invalid credentials"
        error = AuthError(custom_message)
        assert str(error) == custom_message
        assert error.reason == custom_message

    def test_auth_error_inheritance(self):
        """Test that AuthError inherits from Exception."""
        error = AuthError()
        assert isinstance(error, Exception)


@pytest.mark.unit
class TestPasswordBackend:
    """Test password authentication backend."""

    def setup_method(self):
        """Set up test fixtures for each test method."""
        self.user_rows = []

        async def find_principals(_db, identifier):
            return [
                row
                for row in self.user_rows
                if identifier in {row.username, row.email}
            ]

        self.backend = PasswordBackend(find_principals=find_principals)
        self.mock_db = AsyncMock()

    def create_mock_user(self, mock_data_factory, **overrides):
        """Create a mock user using data factory for consistency."""
        user_data = mock_data_factory.create_user_data(**overrides)
        user = MagicMock(spec=User)
        user.id = uuid4()
        user.username = user_data["username"]
        user.email = user_data["email"]
        user.password_hash = (
            hash_pw(user_data["password"]) if user_data.get("password") else None
        )
        user.is_active = user_data["is_active"]
        user.tenant_id = uuid4()
        return user

    @pytest.mark.asyncio
    async def test_authenticate_with_valid_username_password(self, mock_data_factory):
        """Test successful authentication with username."""
        mock_user = self.create_mock_user(mock_data_factory)
        self.user_rows = [mock_user]

        # Use the password from the mock user creation
        test_password = "SecurePassword123!"  # Default from factory
        result = await self.backend.authenticate(
            self.mock_db, mock_user.username, test_password
        )

        assert result == mock_user

    @pytest.mark.asyncio
    async def test_authenticate_with_valid_email_password(self, mock_data_factory):
        """Test successful authentication with email."""
        mock_user = self.create_mock_user(mock_data_factory)
        self.user_rows = [mock_user]

        test_password = "SecurePassword123!"
        result = await self.backend.authenticate(
            self.mock_db, mock_user.email, test_password
        )

        assert result == mock_user

    @pytest.mark.asyncio
    async def test_authenticate_with_invalid_credentials(self, mock_data_factory):
        """Test authentication with invalid password."""
        mock_user = self.create_mock_user(mock_data_factory)
        self.user_rows = [mock_user]

        # Test authentication with wrong password
        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(
                self.mock_db, mock_user.username, "WrongPassword!"
            )

        assert exc_info.value.reason == "invalid username/email or password"

    @pytest.mark.asyncio
    async def test_authenticate_with_nonexistent_user(self):
        """Test authentication with nonexistent user."""
        self.user_rows = []

        # Test authentication
        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, "nonexistent", "password")

        assert exc_info.value.reason == "invalid username/email or password"

    @pytest.mark.asyncio
    async def test_authenticate_with_inactive_user(self):
        """Test authentication with inactive user."""
        self.user_rows = [MagicMock(username="testuser", email="test@example.com", is_active=False)]

        # Test authentication
        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(
                self.mock_db, "testuser", "TestPassword123!"
            )

        assert exc_info.value.reason == "invalid username/email or password"

    @pytest.mark.asyncio
    async def test_authenticate_with_none_password_hash(self, mock_data_factory):
        """Test authentication when user has no password hash."""
        # Create mock user with None password hash
        mock_user = self.create_mock_user(mock_data_factory, password=None)
        mock_user.password_hash = None
        self.user_rows = [mock_user]

        # Test authentication
        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(
                self.mock_db, mock_user.username, "TestPassword123!"
            )

        assert exc_info.value.reason == "invalid username/email or password"

    @pytest.mark.asyncio
    async def test_get_user_candidates_filter_identifier_and_active(self, mock_data_factory):
        """Candidate lookup returns active users matched by username or email."""
        active_user = self.create_mock_user(mock_data_factory, username="testuser", email="test@example.com")
        inactive_user = self.create_mock_user(mock_data_factory, username="testuser", is_active=False)
        other_user = self.create_mock_user(mock_data_factory, username="other")
        self.user_rows = [inactive_user, other_user, active_user]

        result = await self.backend._get_user_candidates(self.mock_db, "testuser")

        assert result == [active_user]

    @pytest.mark.asyncio
    async def test_authenticate_with_empty_identifier(self):
        """Test authentication with empty identifier."""
        self.user_rows = []

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, "", "password")

        assert exc_info.value.reason == "invalid username/email or password"

    @pytest.mark.asyncio
    async def test_authenticate_with_empty_password(self, mock_data_factory):
        """Test authentication with empty password."""
        mock_user = self.create_mock_user(mock_data_factory)
        self.user_rows = [mock_user]

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, mock_user.username, "")

        assert exc_info.value.reason == "invalid username/email or password"


@pytest.mark.unit
class TestBackendIntegration:
    """Integration tests for backend components working together."""

    @pytest.mark.asyncio
    async def test_password_and_api_key_backends_work_independently(self):
        """Test that both backends can be used independently."""
        password_backend = PasswordBackend(find_principals=AsyncMock(return_value=[]))
        api_key_backend = ApiKeyBackend(
            digest_key=lambda value: value,
            find_api_keys=AsyncMock(return_value=[]),
            find_service_keys=AsyncMock(return_value=[]),
            resolve_user=AsyncMock(return_value=None),
            mark_used=AsyncMock(),
        )

        # Verify they are different instances
        assert password_backend is not api_key_backend
        assert isinstance(password_backend, PasswordBackend)
        assert isinstance(api_key_backend, ApiKeyBackend)

        # Verify they have different methods
        assert hasattr(password_backend, "authenticate")
        assert hasattr(api_key_backend, "authenticate")
        assert hasattr(password_backend, "_get_user_candidates")
        assert hasattr(api_key_backend, "_get_key_row")
        assert hasattr(api_key_backend, "_get_service_key_row")

    def test_auth_error_consistency(self):
        """Test that AuthError is consistent across backends."""
        # Both backends should raise the same AuthError type
        error1 = AuthError("password error")
        error2 = AuthError("api key error")

        assert isinstance(error1, type(error2))
        assert isinstance(error1, AuthError)
        assert isinstance(error2, AuthError)
