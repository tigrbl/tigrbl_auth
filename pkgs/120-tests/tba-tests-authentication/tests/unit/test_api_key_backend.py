"""API key backend authentication and failure cases."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from tba_credentials.backends import AuthError, ApiKeyBackend
from tba_storage_core.tables import (
    CredentialApiKey,
    CredentialServiceKey,
    ServiceIdentity,
    User,
)


@pytest.mark.unit
class TestApiKeyBackend:
    """Test API key authentication backend."""

    def setup_method(self):
        """Set up test fixtures for each test method."""
        self.api_key_rows = []
        self.service_key_rows = []

        async def find_api_keys(_db, digest):
            return [row for row in self.api_key_rows if row.digest == digest]

        async def find_service_keys(_db, digest):
            return [row for row in self.service_key_rows if row.digest == digest]

        async def resolve_user(_db, row):
            return getattr(row, "user", None)

        async def mark_used(_db, row):
            row.touch()

        self.backend = ApiKeyBackend(
            digest_key=CredentialApiKey.digest_of,
            find_api_keys=find_api_keys,
            find_service_keys=find_service_keys,
            resolve_user=resolve_user,
            mark_used=mark_used,
        )
        self.mock_db = AsyncMock()

    def create_mock_user(self, mock_data_factory, **overrides):
        """Create a mock user using data factory for consistency."""
        user_data = mock_data_factory.create_user_data(**overrides)
        user = MagicMock(spec=User)
        user.id = uuid4()
        user.username = user_data["username"]
        user.email = user_data["email"]
        user.is_active = user_data["is_active"]
        user.tenant_id = uuid4()
        return user

    def create_mock_service(self, mock_data_factory, **overrides):
        """Create a mock service using data factory patterns."""
        service_data = {"name": f"service-{uuid4().hex[:8]}", "is_active": True}
        service_data.update(overrides)

        service = MagicMock(spec=ServiceIdentity)
        service.id = uuid4()
        service.name = service_data["name"]
        service.is_active = service_data["is_active"]
        service.tenant_id = uuid4()
        return service

    def create_mock_api_key(
        self, mock_data_factory, user=None, raw_key=None, **overrides
    ):
        """Create a mock API key using data factory patterns."""
        if raw_key is None:
            api_key_data = mock_data_factory.create_api_key_data(**overrides)
            raw_key = api_key_data["raw_key"]

        api_key = MagicMock(spec=CredentialApiKey)
        api_key.id = uuid4()
        api_key.user = user or self.create_mock_user(mock_data_factory)
        api_key.label = f"Test API Key {uuid4().hex[:8]}"
        api_key.digest = CredentialApiKey.digest_of(raw_key)
        api_key.valid_to = overrides.get("valid_to")
        api_key.touch = MagicMock()
        api_key.valid_from = None
        return api_key

    def create_mock_service_key(
        self, mock_data_factory, service=None, raw_key=None, **overrides
    ):
        """Create a mock service key using data factory patterns."""
        if raw_key is None:
            raw_key = f"service-key-{uuid4().hex[:8]}"

        service_key = MagicMock(spec=CredentialServiceKey)
        service_key.id = uuid4()
        service_key.service_identity = service or self.create_mock_service(mock_data_factory)
        service_key.label = f"Test Service Key {uuid4().hex[:8]}"
        service_key.digest = CredentialServiceKey.digest_of(raw_key)
        service_key.valid_to = overrides.get("valid_to")
        service_key.touch = MagicMock()
        service_key.valid_from = None
        return service_key

    def create_mock_client(self, mock_data_factory, **overrides):
        """Create a Client instance with hashed secret."""
        client_data = mock_data_factory.create_client_data(**overrides)
        client_secret = client_data["client_secret"]
        client = MagicMock()
        client.is_active = client_data["is_active"]
        client.verify_secret = MagicMock(side_effect=lambda s: s == client_secret)
        return client, client_secret

    @pytest.mark.asyncio
    async def test_authenticate_with_valid_api_key(self, mock_data_factory):
        """Test successful authentication with valid API key."""
        api_key_data = mock_data_factory.create_api_key_data()
        raw_key = api_key_data["raw_key"]

        mock_user = self.create_mock_user(mock_data_factory)
        mock_api_key = self.create_mock_api_key(
            mock_data_factory, user=mock_user, raw_key=raw_key
        )

        self.api_key_rows = [mock_api_key]

        principal, key_type = await self.backend.authenticate(self.mock_db, raw_key)

        assert principal == mock_user
        assert key_type == "user"
        mock_api_key.touch.assert_called_once()

    @pytest.mark.asyncio
    async def test_authenticate_with_valid_service_key(self, mock_data_factory):
        """Test successful authentication with valid service key."""
        raw_key = f"service-key-{uuid4().hex[:8]}"
        mock_service = self.create_mock_service(mock_data_factory)
        mock_service_key = self.create_mock_service_key(
            mock_data_factory, service=mock_service, raw_key=raw_key
        )

        self.service_key_rows = [mock_service_key]

        principal, key_type = await self.backend.authenticate(self.mock_db, raw_key)

        assert principal == mock_service
        assert key_type == "service_identity"
        mock_service_key.touch.assert_called_once()

    @pytest.mark.asyncio
    async def test_authenticate_with_invalid_api_key(self):
        """Test authentication with invalid API key."""
        self.api_key_rows = []
        self.service_key_rows = []

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, "invalid-key")

        assert exc_info.value.reason == "API key invalid, revoked, or expired"

    @pytest.mark.asyncio
    async def test_authenticate_with_expired_api_key(self, mock_data_factory):
        """Test authentication with expired API key."""
        raw_key = "expired-api-key-12345"

        self.api_key_rows = [
            self.create_mock_api_key(
                mock_data_factory,
                raw_key=raw_key,
                valid_to=datetime.now(timezone.utc) - timedelta(seconds=1),
            )
        ]

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, raw_key)

        assert exc_info.value.reason == "API key invalid, revoked, or expired"

    @pytest.mark.asyncio
    async def test_authenticate_with_inactive_user(self, mock_data_factory):
        """Test authentication with API key for inactive user."""
        api_key_data = mock_data_factory.create_api_key_data()
        raw_key = api_key_data["raw_key"]

        mock_user = self.create_mock_user(mock_data_factory, is_active=False)
        mock_api_key = self.create_mock_api_key(
            mock_data_factory, user=mock_user, raw_key=raw_key
        )

        self.api_key_rows = [mock_api_key]

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, raw_key)

        assert exc_info.value.reason == "user is inactive"
        # touch should not be called for inactive users
        mock_api_key.touch.assert_not_called()

    @pytest.mark.asyncio
    async def test_authenticate_with_inactive_service(self, mock_data_factory):
        """Test authentication with service key for inactive service."""
        raw_key = f"service-key-{uuid4().hex[:8]}"
        mock_service = self.create_mock_service(mock_data_factory, is_active=False)
        mock_service_key = self.create_mock_service_key(
            mock_data_factory, service=mock_service, raw_key=raw_key
        )

        self.service_key_rows = [mock_service_key]

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, raw_key)

        assert exc_info.value.reason == "service identity is inactive"
        # touch should not be called for inactive services
        mock_service_key.touch.assert_not_called()

    @pytest.mark.asyncio
    async def test_key_last_used_timestamp_updated(self, mock_data_factory):
        """Test that API key last_used timestamp is updated via touch()."""
        api_key_data = mock_data_factory.create_api_key_data()
        raw_key = api_key_data["raw_key"]

        mock_user = self.create_mock_user(mock_data_factory)
        mock_api_key = self.create_mock_api_key(
            mock_data_factory, user=mock_user, raw_key=raw_key
        )

        self.api_key_rows = [mock_api_key]

        await self.backend.authenticate(self.mock_db, raw_key)

        # Verify touch was called to update last_used timestamp
        mock_api_key.touch.assert_called_once()

    @pytest.mark.asyncio
    async def test_service_key_last_used_timestamp_updated(self, mock_data_factory):
        """Test that service key last_used timestamp is updated via touch()."""
        raw_key = f"service-key-{uuid4().hex[:8]}"
        mock_service = self.create_mock_service(mock_data_factory)
        mock_service_key = self.create_mock_service_key(
            mock_data_factory, service=mock_service, raw_key=raw_key
        )

        self.service_key_rows = [mock_service_key]

        await self.backend.authenticate(self.mock_db, raw_key)

        # Verify touch was called to update last_used timestamp
        mock_service_key.touch.assert_called_once()

    @pytest.mark.asyncio
    async def test_client_secret_is_not_accepted_as_an_api_key(self, mock_data_factory):
        """Client-secret authentication requires its explicit capability and client id."""
        _client, raw_secret = self.create_mock_client(mock_data_factory)

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, raw_secret)

        assert exc_info.value.reason == "API key invalid, revoked, or expired"

    @pytest.mark.asyncio
    async def test_get_key_row_filters_expired_keys(self, mock_data_factory):
        """API key lookup rejects expired keys."""
        test_digest = "test-digest"
        expired = self.create_mock_api_key(
            mock_data_factory,
            raw_key="raw",
            valid_to=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        expired.digest = test_digest
        self.api_key_rows = [expired]

        row = await self.backend._get_key_row(self.mock_db, test_digest)

        assert row is None

    @pytest.mark.asyncio
    async def test_get_service_key_row_filters_expired_keys(self, mock_data_factory):
        """Credential service key lookup rejects expired keys."""
        test_digest = "test-digest"
        expired = self.create_mock_service_key(
            mock_data_factory,
            raw_key="raw",
            valid_to=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        expired.digest = test_digest
        self.service_key_rows = [expired]

        row = await self.backend._get_service_key_row(self.mock_db, test_digest)

        assert row is None

    @pytest.mark.asyncio
    async def test_authenticate_with_empty_api_key(self):
        """Test authentication with empty API key."""
        self.api_key_rows = []
        self.service_key_rows = []

        with pytest.raises(AuthError) as exc_info:
            await self.backend.authenticate(self.mock_db, "")

        assert exc_info.value.reason == "API key invalid, revoked, or expired"

    @pytest.mark.asyncio
    async def test_digest_of_called_correctly(self, monkeypatch):
        """Test that CredentialApiKey.digest_of is called with the raw key."""
        raw_key = "test-api-key-12345"
        calls = []

        def _digest_of(value):
            calls.append(value)
            return "mocked-digest"

        monkeypatch.setattr(self.backend, "_digest_key", _digest_of)

        try:
            await self.backend.authenticate(self.mock_db, raw_key)
        except AuthError:
            pass  # Expected

        assert calls == [raw_key]
