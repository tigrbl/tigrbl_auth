"""
Unit tests for tba_server_identity.security.security_deps module.

Tests dependency functions including database sessions,
authentication, principal resolution, and error handling.
"""

import uuid
from unittest.mock import MagicMock, patch, AsyncMock

import pytest
from tigrbl.runtime.status import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from tigrbl.requests import Request

from tba_server_identity.security.security_deps import (
    get_current_principal,
    get_principal,
    principal_var,
)


def _request() -> MagicMock:
    request = MagicMock(spec=Request)
    request.scope = {"type": "http", "method": "GET", "path": "/"}
    request.state = MagicMock()
    return request


@pytest.mark.unit
class TestGetCurrentPrincipal:
    """Test get_current_principal dependency functionality."""

    @pytest.mark.asyncio
    async def test_get_current_principal_with_valid_api_key(self):
        """Test principal resolution with valid API key."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        api_key = "valid-api-key-12345"

        with patch(
            "tba_server_identity.security.security_deps._user_from_api_key", return_value=mock_user
        ):
            request = _request()
            principal = await get_current_principal(
                request,
                authorization="",
                api_key=api_key,
                db=mock_db,
            )

            assert principal is not None
            assert principal.id == mock_user.id

    @pytest.mark.asyncio
    async def test_get_current_principal_with_valid_jwt(self):
        """Test principal resolution with valid JWT token."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        authorization = "Bearer valid.jwt.token"

        with (
            patch("tba_server_identity.security.security_deps._user_from_jwt", return_value=mock_user),
            patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder,
        ):
            mock_coder.async_decode = AsyncMock(return_value={"sub": str(mock_user.id)})
            request = _request()
            principal = await get_current_principal(
                request,
                authorization=authorization,
                api_key=None,
                db=mock_db,
            )

            assert principal is not None
            assert principal.id == mock_user.id

    @pytest.mark.asyncio
    async def test_get_current_principal_api_key_takes_precedence(self):
        """Test that API key takes precedence over JWT when both are provided."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        api_key = "valid-api-key-12345"
        authorization = "Bearer valid.jwt.token"

        with patch(
            "tba_server_identity.security.security_deps._user_from_api_key", return_value=mock_user
        ) as mock_api:
            with patch(
                "tba_server_identity.security.security_deps._user_from_jwt", return_value=mock_user
            ) as mock_jwt:
                request = _request()
                principal = await get_current_principal(
                    request,
                    authorization=authorization,
                    api_key=api_key,
                    db=mock_db,
                )

                assert principal is not None
                assert principal.id == mock_user.id

                # API key should be checked first
                mock_api.assert_called_once_with(api_key, mock_db)
                # JWT should not be checked when API key succeeds
                mock_jwt.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_current_principal_falls_back_to_jwt(self):
        """Test fallback to JWT when API key is invalid."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()

        mock_db = AsyncMock(spec=AsyncSession)
        api_key = "invalid-api-key"
        authorization = "Bearer valid.jwt.token"

        with patch("tba_server_identity.security.security_deps._user_from_api_key", return_value=None):
            with patch(
                "tba_server_identity.security.security_deps._user_from_jwt", return_value=mock_user
            ), patch("tba_server_identity.security.security_deps._jwt_coder") as mock_coder:
                mock_coder.async_decode = AsyncMock(return_value={"sub": str(mock_user.id)})
                request = _request()
                principal = await get_current_principal(
                    request,
                    authorization=authorization,
                    api_key=api_key,
                    db=mock_db,
                )

                assert principal is not None
                assert principal.id == mock_user.id

    @pytest.mark.asyncio
    async def test_get_current_principal_with_no_credentials(self):
        """Test principal resolution with no credentials raises HTTP 401."""
        mock_db = AsyncMock(spec=AsyncSession)

        request = _request()
        with pytest.raises(HTTPException) as exc_info:
            await get_current_principal(
                request, authorization="", api_key=None, db=mock_db
            )

        assert exc_info.value.status_code == 401
        assert "invalid or missing credentials" in exc_info.value.detail
        assert exc_info.value.headers == {"WWW-Authenticate": 'Bearer realm="authn"'}

    @pytest.mark.asyncio
    async def test_get_current_principal_with_invalid_bearer_format(self):
        """Test principal resolution with malformed Bearer token."""
        mock_db = AsyncMock(spec=AsyncSession)
        authorization = "InvalidFormat token"

        request = _request()
        with pytest.raises(HTTPException) as exc_info:
            await get_current_principal(
                request,
                authorization=authorization,
                api_key=None,
                db=mock_db,
            )

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_get_current_principal_with_invalid_credentials(self):
        """Test principal resolution with invalid API key and JWT."""
        mock_db = AsyncMock(spec=AsyncSession)
        api_key = "invalid-api-key"
        authorization = "Bearer invalid.jwt.token"

        with patch("tba_server_identity.security.security_deps._user_from_api_key", return_value=None):
            with patch("tba_server_identity.security.security_deps._user_from_jwt", return_value=None):
                request = _request()
                with pytest.raises(HTTPException) as exc_info:
                    await get_current_principal(
                        request,
                        authorization=authorization,
                        api_key=api_key,
                        db=mock_db,
                    )

                assert exc_info.value.status_code == 401


@pytest.mark.unit
class TestGetPrincipal:
    """Test get_principal Tigrbl-compatible dependency."""

    @pytest.mark.asyncio
    async def test_get_principal_with_valid_credentials(self):
        """Test principal dict creation with valid credentials."""
        # Create mock user with tenant relationship
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()
        tenant_id = uuid.uuid4()
        mock_user.tenant_id = tenant_id

        mock_request = MagicMock(spec=Request)
        mock_request.state = MagicMock()
        mock_db = AsyncMock(spec=AsyncSession)

        api_key = "valid-api-key-12345"

        with patch(
            "tba_server_identity.security.security_deps.get_current_principal", return_value=mock_user
        ):
            principal = await get_principal(
                request=mock_request, authorization="", api_key=api_key, db=mock_db
            )

            assert principal == {"sub": str(mock_user.id), "tid": str(tenant_id)}

    @pytest.mark.asyncio
    async def test_get_principal_sets_request_state(self):
        """Test that get_principal sets the principal in request state."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()
        tenant_id = uuid.uuid4()
        mock_user.tenant_id = tenant_id

        mock_request = MagicMock(spec=Request)
        mock_request.state = MagicMock()
        mock_db = AsyncMock(spec=AsyncSession)

        with patch(
            "tba_server_identity.security.security_deps.get_current_principal", return_value=mock_user
        ):
            await get_principal(
                request=mock_request,
                authorization="Bearer valid.jwt.token",
                api_key=None,
                db=mock_db,
            )

            # Verify request state is set
            expected_principal = {"sub": str(mock_user.id), "tid": str(tenant_id)}
            assert mock_request.state.principal == expected_principal

    @pytest.mark.asyncio
    async def test_get_principal_sets_context_var(self):
        """Test that get_principal sets the principal context variable."""
        mock_user = MagicMock()
        mock_user.id = uuid.uuid4()
        tenant_id = uuid.uuid4()
        mock_user.tenant_id = tenant_id

        mock_request = MagicMock(spec=Request)
        mock_request.state = MagicMock()
        mock_db = AsyncMock(spec=AsyncSession)

        # Clear any existing context
        principal_var.set(None)

        with patch(
            "tba_server_identity.security.security_deps.get_current_principal", return_value=mock_user
        ):
            await get_principal(
                request=mock_request,
                authorization="Bearer valid.jwt.token",
                api_key=None,
                db=mock_db,
            )

            # Verify context variable is set
            expected_principal = {"sub": str(mock_user.id), "tid": str(tenant_id)}
            assert principal_var.get() == expected_principal

    @pytest.mark.asyncio
    async def test_get_principal_with_authentication_failure(self):
        """Test get_principal when authentication fails."""
        mock_request = MagicMock(spec=Request)
        mock_request.state = MagicMock()
        mock_db = AsyncMock(spec=AsyncSession)

        with patch(
            "tba_server_identity.security.security_deps.get_current_principal"
        ) as mock_get_current:
            mock_get_current.side_effect = HTTPException(
                status_code=401, detail="invalid credentials"
            )

            with pytest.raises(HTTPException) as exc_info:
                await get_principal(
                    request=mock_request, authorization="", api_key=None, db=mock_db
                )

            assert exc_info.value.status_code == 401
