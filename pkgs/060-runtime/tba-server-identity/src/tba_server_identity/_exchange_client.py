"""Client authentication and grants for RFC 8693 token exchange."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from tigrbl import Request
from tigrbl.runtime.status import HTTPException, status
from tba_runtime_identity.settings import settings
from tba_primitives_identity.errors import InvalidTokenError
from tba_protocol_oauth.standards.authorization_server_metadata import ISSUER
from tba_protocol_oauth.standards.oauth_security_bcp import (
    TOKEN_EXCHANGE_GRANT_TYPE,
)
from tba_protocol_oauth.standards.jwt_assertion_replay import ReplayUnavailable


from . import token_request as _token_endpoint
from .security.client_assertions import consume_client_assertion


def _single_form_value(
    data: Mapping[str, str | list[str]],
    name: str,
) -> str | None:
    value = data.get(name)
    if isinstance(value, list):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_request",
                "error_description": f"duplicate {name} parameters are not allowed",
            },
        )
    if value is None:
        return None
    return str(value)


def _invalid_client(description: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        {"error": "invalid_client", "error_description": description},
    )


def _registration_metadata(registration: object | None) -> dict[str, object]:
    metadata = (
        getattr(registration, "registration_metadata", None)
        if registration is not None
        else None
    )
    return dict(metadata) if isinstance(metadata, dict) else {}


def _word_values(value: object, *, field: str) -> tuple[str, ...]:
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        return tuple(dict.fromkeys(value.split()))
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        if not all(isinstance(item, str) for item in value):
            raise _invalid_client(f"invalid registered {field}")
        return tuple(dict.fromkeys(item for item in value if item))
    raise _invalid_client(f"invalid registered {field}")


@dataclass(frozen=True, slots=True)
class _AuthenticatedExchangeClient:
    client_id: str
    tenant_id: str
    allowed_scopes: tuple[str, ...]
    allowed_audiences: tuple[str, ...]


async def _authenticate_exchange_client(
    *,
    request: Request,
    db: object,
    data: Mapping[str, str | list[str]],
    deployment: object,
) -> _AuthenticatedExchangeClient:
    """Authenticate a registered client and resolve its exchange policy."""

    authorization = _token_endpoint._header(request, "Authorization")
    body_client_id = (_single_form_value(data, "client_id") or "").strip()
    client_secret = (_single_form_value(data, "client_secret") or "").strip()
    client_assertion = (_single_form_value(data, "client_assertion") or "").strip()
    client_assertion_type = (
        _single_form_value(data, "client_assertion_type") or ""
    ).strip()
    client_id = body_client_id or None
    basic_client_id: str | None = None

    if authorization:
        if not authorization.startswith("Basic "):
            raise _invalid_client("unsupported client authorization scheme")
        try:
            encoded = authorization.split(" ", 1)[1]
            decoded = _token_endpoint.base64.b64decode(encoded, validate=True).decode(
                "utf-8"
            )
            basic_client_id, client_secret = decoded.split(":", 1)
        except Exception as exc:
            raise _invalid_client("malformed client credentials") from exc
        if not basic_client_id or not client_secret:
            raise _invalid_client("client credentials are required")
        client_id = basic_client_id

    policy = _token_endpoint.runtime_security_profile(deployment)
    token_endpoint_audiences = _token_endpoint._token_endpoint_audiences(deployment)
    assertion_audience: str | set[str] = (
        str(getattr(deployment, "issuer", None) or ISSUER)
        if policy.fapi_mode
        else token_endpoint_audiences
    )
    provisional_assertion_claims: dict[str, object] | None = None
    if client_assertion:
        try:
            provisional_assertion_claims = (
                _token_endpoint.authenticate_client_assertion(
                    client_assertion_type=client_assertion_type,
                    client_assertion=client_assertion,
                    audience=assertion_audience,
                    client_id=client_id,
                )
            )
        except (InvalidTokenError, ValueError) as exc:
            raise _invalid_client(str(exc)) from exc
        client_id = str(provisional_assertion_claims.get("iss") or "") or None

    if not client_id:
        raise _invalid_client("client authentication is required")
    client, registration = await _token_endpoint._load_client(db, client_id)
    if client is None or getattr(registration, "disabled_at", None) is not None:
        raise _invalid_client("unknown or disabled client")

    metadata = _registration_metadata(registration)
    registered_auth_method = _token_endpoint._registered_token_endpoint_auth_method(
        registration
    )
    if policy.fapi_mode and registered_auth_method not in set(
        policy.allowed_client_auth_methods
    ):
        raise _invalid_client("registered client authentication method is not allowed")

    if registered_auth_method == "client_secret_basic":
        if basic_client_id is None or client_assertion:
            raise _invalid_client("client_secret_basic authentication is required")
    elif registered_auth_method == "client_secret_post":
        if authorization or client_assertion or not client_secret:
            raise _invalid_client("client_secret_post authentication is required")
    elif registered_auth_method == _token_endpoint.PRIVATE_KEY_JWT_AUTH_METHOD:
        if authorization or client_secret or provisional_assertion_claims is None:
            raise _invalid_client("private_key_jwt authentication is required")
        try:
            claims = _token_endpoint.authenticate_client_assertion(
                client_assertion_type=client_assertion_type,
                client_assertion=client_assertion,
                audience=assertion_audience,
                client_id=str(client.id),
                token_endpoint_auth_method=registered_auth_method,
            )
            await consume_client_assertion(db, client, claims)
        except ReplayUnavailable as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                {"error": "temporarily_unavailable"},
            ) from exc
        except (InvalidTokenError, ValueError) as exc:
            raise _invalid_client(str(exc)) from exc
    elif registered_auth_method in _token_endpoint.SUPPORTED_MTLS_AUTH_METHODS:
        if authorization or client_secret or client_assertion:
            raise _invalid_client("mTLS client authentication is required")
        try:
            _token_endpoint.authenticate_mtls_client(
                metadata,
                _token_endpoint.presented_certificate_thumbprint(request),
                presented_certificate_pem=(
                    _token_endpoint.presented_certificate_pem(request)
                ),
                token_endpoint_auth_method=registered_auth_method,
            )
        except ValueError as exc:
            raise _invalid_client(str(exc)) from exc
    else:
        raise _invalid_client(
            "registered client authentication method is not supported"
        )

    if registered_auth_method in {"client_secret_basic", "client_secret_post"}:
        authenticated = (
            _token_endpoint.client_secret_authentication.verify_client_record(
                client,
                client_secret,
            )
        )
        if not authenticated.authenticated:
            raise _invalid_client("invalid client credentials")

    if body_client_id and body_client_id != str(client.id):
        raise _invalid_client("client_id does not match authenticated client")
    registered_grants = _word_values(
        getattr(client, "grant_types", ()),
        field="grant_types",
    )
    if TOKEN_EXCHANGE_GRANT_TYPE not in registered_grants:
        raise _invalid_client("client is not authorized for token exchange")

    target = str(
        getattr(deployment, "protected_resource_identifier", None)
        or settings.protected_resource_identifier
        or ""
    ).strip()
    if not target:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                "error": "invalid_target",
                "error_description": "no exchange target configured",
            },
        )
    return _AuthenticatedExchangeClient(
        client_id=str(client.id),
        tenant_id=str(client.tenant_id),
        allowed_scopes=_word_values(metadata.get("scope"), field="scope"),
        allowed_audiences=(target,),
    )
