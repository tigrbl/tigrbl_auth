"""RFC 8693 token-exchange orchestration over normalized capabilities."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
from typing import Any, Dict, Final
from urllib.parse import parse_qs
from uuid import UUID

from tigrbl import Request
from tigrbl.runtime.status import HTTPException, status
from tba_contracts_identity.oauth.exchange import (
    TokenExchangeContext,
    TokenExchangeRequest,
    TokenExchangeResponse,
    TokenExchangeSenderConstraint,
)
from tba_runtime_identity.settings import settings
from tba_runtime_identity.deployment import deployment_from_request
from tba_primitives_identity.errors import InvalidTokenError
from tba_provider_security_authorization_provenance_builder import (
    build_authorization_decision_trace,
    build_delegation_provenance,
)
from tba_provider_identity_jose.jwt_coder import JWTCoder
from tba_protocol_oauth.standards.resource_indicators import select_resource_indicator
from tba_protocol_oauth.standards.resource_verifier_contract import build_protected_resource_verifier_contract
from tba_protocol_oauth.standards.authorization_server_metadata import ISSUER
from tba_protocol_oauth.standards.oauth_security_bcp import (
    TOKEN_EXCHANGE_GRANT_TYPE,
    OAuthPolicyViolation,
    dpop_proof_from_request,
    validate_sender_constraint_async,
)
from tba_runtime_identity_storage.dpop_state import (
    check_and_store_dpop_replay,
    consume_dpop_nonce,
)
from tba_protocol_oauth.standards.jwt_assertion_replay import ReplayUnavailable
from tba_capability_token_exchange import TokenExchangeCapability

from tba_runtime_identity_storage.ops.audit import append_audit_event_async
from tba_runtime_identity_storage.revocation import is_revoked_async
from tba_runtime_identity_storage.token_persistence import upsert_token_record_async

from . import token_request as _token_endpoint
from .security.client_assertions import consume_client_assertion


RFC8693_SPEC_URL: Final[str] = 'https://www.rfc-editor.org/rfc/rfc8693'
SUPPORTED_REQUESTED_TOKEN_TYPES: Final[tuple[str, ...]] = (
    'urn:ietf:params:oauth:token-type:access_token',
    'access_token',
)
SUPPORTED_SUBJECT_TOKEN_TYPES: Final[tuple[str, ...]] = (
    'urn:ietf:params:oauth:token-type:access_token',
    'access_token',
)




_jwt_coder: JWTCoder | None = None



async def _get_jwt_coder() -> JWTCoder:
    global _jwt_coder
    if _jwt_coder is not None:
        candidate = _jwt_coder
        if callable(candidate) and not hasattr(candidate, "async_decode"):
            candidate = candidate()
        if hasattr(candidate, "__await__"):
            candidate = await candidate
        return candidate
    _jwt_coder = await JWTCoder.async_default(
        revocation_checker=is_revoked_async,
    )
    return _jwt_coder



def _parse_form(request: Request) -> Dict[str, str | list[str]]:
    body = getattr(request, 'body', b'') or b''
    parsed = parse_qs(body.decode('utf-8'), keep_blank_values=True)
    payload: Dict[str, str | list[str]] = {}
    for key, values in parsed.items():
        payload[key] = values[-1] if len(values) == 1 else values
    return payload



def _normalize_requested_token_type(value: Any) -> str:
    requested = str(value or SUPPORTED_REQUESTED_TOKEN_TYPES[0])
    if requested not in SUPPORTED_REQUESTED_TOKEN_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {'error': 'invalid_request', 'error_description': 'unsupported requested_token_type'})
    return requested



def _actor_claim(actor_claims: dict[str, Any] | None) -> dict[str, str] | None:
    if not actor_claims:
        return None
    actor_sub = str(actor_claims.get('sub') or '')
    if not actor_sub:
        return None
    return {'sub': actor_sub}


def _header_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _hash_token(value: str | None) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _single_form_value(
    data: Mapping[str, str | list[str]],
    name: str,
) -> str | None:
    value = data.get(name)
    if isinstance(value, list):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'duplicate {name} parameters are not allowed',
            },
        )
    if value is None:
        return None
    return str(value)


def _invalid_client(description: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        {'error': 'invalid_client', 'error_description': description},
    )


def _registration_metadata(registration: object | None) -> dict[str, object]:
    metadata = (
        getattr(registration, 'registration_metadata', None)
        if registration is not None
        else None
    )
    return dict(metadata) if isinstance(metadata, dict) else {}


def _word_values(value: object, *, field: str) -> tuple[str, ...]:
    if value is None or value == '':
        return ()
    if isinstance(value, str):
        return tuple(dict.fromkeys(value.split()))
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        if not all(isinstance(item, str) for item in value):
            raise _invalid_client(f'invalid registered {field}')
        return tuple(dict.fromkeys(item for item in value if item))
    raise _invalid_client(f'invalid registered {field}')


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

    authorization = _token_endpoint._header(request, 'Authorization')
    body_client_id = (_single_form_value(data, 'client_id') or '').strip()
    client_secret = (_single_form_value(data, 'client_secret') or '').strip()
    client_assertion = (_single_form_value(data, 'client_assertion') or '').strip()
    client_assertion_type = (
        _single_form_value(data, 'client_assertion_type') or ''
    ).strip()
    client_id = body_client_id or None
    basic_client_id: str | None = None

    if authorization:
        if not authorization.startswith('Basic '):
            raise _invalid_client('unsupported client authorization scheme')
        try:
            encoded = authorization.split(' ', 1)[1]
            decoded = _token_endpoint.base64.b64decode(
                encoded, validate=True
            ).decode('utf-8')
            basic_client_id, client_secret = decoded.split(':', 1)
        except Exception as exc:
            raise _invalid_client('malformed client credentials') from exc
        if not basic_client_id or not client_secret:
            raise _invalid_client('client credentials are required')
        client_id = basic_client_id

    policy = _token_endpoint.runtime_security_profile(deployment)
    token_endpoint_audiences = _token_endpoint._token_endpoint_audiences(deployment)
    assertion_audience: str | set[str] = (
        str(getattr(deployment, 'issuer', None) or ISSUER)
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
        client_id = str(provisional_assertion_claims.get('iss') or '') or None

    if not client_id:
        raise _invalid_client('client authentication is required')
    client, registration = await _token_endpoint._load_client(db, client_id)
    if client is None or getattr(registration, 'disabled_at', None) is not None:
        raise _invalid_client('unknown or disabled client')

    metadata = _registration_metadata(registration)
    registered_auth_method = _token_endpoint._registered_token_endpoint_auth_method(
        registration
    )
    if policy.fapi_mode and registered_auth_method not in set(
        policy.allowed_client_auth_methods
    ):
        raise _invalid_client('registered client authentication method is not allowed')

    if registered_auth_method == 'client_secret_basic':
        if basic_client_id is None or client_assertion:
            raise _invalid_client('client_secret_basic authentication is required')
    elif registered_auth_method == 'client_secret_post':
        if authorization or client_assertion or not client_secret:
            raise _invalid_client('client_secret_post authentication is required')
    elif registered_auth_method == _token_endpoint.PRIVATE_KEY_JWT_AUTH_METHOD:
        if authorization or client_secret or provisional_assertion_claims is None:
            raise _invalid_client('private_key_jwt authentication is required')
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
                {'error': 'temporarily_unavailable'},
            ) from exc
        except (InvalidTokenError, ValueError) as exc:
            raise _invalid_client(str(exc)) from exc
    elif registered_auth_method in _token_endpoint.SUPPORTED_MTLS_AUTH_METHODS:
        if authorization or client_secret or client_assertion:
            raise _invalid_client('mTLS client authentication is required')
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
        raise _invalid_client('registered client authentication method is not supported')

    if registered_auth_method in {'client_secret_basic', 'client_secret_post'}:
        authenticated = _token_endpoint.client_secret_authentication.verify_client_record(
            client,
            client_secret,
        )
        if not authenticated.authenticated:
            raise _invalid_client('invalid client credentials')

    if body_client_id and body_client_id != str(client.id):
        raise _invalid_client('client_id does not match authenticated client')
    registered_grants = _word_values(
        getattr(client, 'grant_types', ()),
        field='grant_types',
    )
    if TOKEN_EXCHANGE_GRANT_TYPE not in registered_grants:
        raise _invalid_client('client is not authorized for token exchange')

    target = str(
        getattr(deployment, 'protected_resource_identifier', None)
        or settings.protected_resource_identifier
        or ''
    ).strip()
    if not target:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {'error': 'invalid_target', 'error_description': 'no exchange target configured'},
        )
    return _AuthenticatedExchangeClient(
        client_id=str(client.id),
        tenant_id=str(client.tenant_id),
        allowed_scopes=_word_values(metadata.get('scope'), field='scope'),
        allowed_audiences=(target,),
    )


async def token_exchange(
    *,
    request: Request,
    db: object,
    dpop: str | None = None,
) -> dict[str, object]:
    """Materialize an RFC 8693 request and delegate normalized execution."""

    deployment = deployment_from_request(request, settings)
    _token_endpoint._enforce_tls(request, deployment)
    if not deployment.flag_enabled('enable_rfc8693'):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f'RFC 8693 disabled: {RFC8693_SPEC_URL}')
    data = _parse_form(request)
    if _single_form_value(data, 'grant_type') != TOKEN_EXCHANGE_GRANT_TYPE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {'error': 'unsupported_grant_type'})
    client = await _authenticate_exchange_client(
        request=request,
        db=db,
        data=data,
        deployment=deployment,
    )
    requested_token_type = _normalize_requested_token_type(
        _single_form_value(data, 'requested_token_type')
    )
    try:
        resources = data.get('resource', ())
        resource_values = (
            tuple(str(item) for item in resources)
            if isinstance(resources, list)
            else ((str(resources),) if resources else ())
        )
        exchange_request = TokenExchangeRequest(
            subject_token=_single_form_value(data, 'subject_token') or '',
            subject_token_type=(
                _single_form_value(data, 'subject_token_type') or ''
            ),
            actor_token=_single_form_value(data, 'actor_token') or None,
            actor_token_type=_single_form_value(data, 'actor_token_type') or None,
            resources=resource_values,
            audience=_single_form_value(data, 'audience') or None,
            scope=_single_form_value(data, 'scope') or None,
            requested_token_type=requested_token_type,
            delegation_grant_id=(
                (_single_form_value(data, 'delegation_grant_id') or '').strip()
                or None
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {'error': 'invalid_request', 'error_description': str(exc)},
        ) from exc

    try:
        if exchange_request.resources:
            select_resource_indicator(
                list(exchange_request.resources),
                audience=exchange_request.audience,
            )
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {'error': 'invalid_target'},
        ) from exc

    try:
        sender_constraint = await validate_sender_constraint_async(
            request,
            deployment,
            dpop_proof=_header_value(dpop) or dpop_proof_from_request(request),
            replay_checker=lambda claims, ttl_s=300: check_and_store_dpop_replay(
                db, claims, ttl_s=ttl_s
            ),
            nonce_consumer=lambda nonce, now=None: consume_dpop_nonce(db, nonce, now=now),
        )
    except OAuthPolicyViolation as exc:
        raise HTTPException(exc.status_code, {'error': exc.error, 'error_description': exc.description}) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {'error': 'invalid_dpop_proof'}) from exc

    verifier_contract = build_protected_resource_verifier_contract(deployment)
    protected_resource_identifier = (
        getattr(deployment, 'protected_resource_identifier', None)
        or settings.protected_resource_identifier
    )
    context = TokenExchangeContext(
        issuer=str(deployment.issuer or ISSUER),
        protected_resource_identifier=(
            str(protected_resource_identifier)
            if protected_resource_identifier
            else None
        ),
        sender_constraint=TokenExchangeSenderConstraint(
            mechanism=sender_constraint.mechanism,
            token_type=sender_constraint.token_type,
            confirmation_claim=sender_constraint.confirmation_claim,
            certificate_thumbprint=sender_constraint.cert_thumbprint,
        ),
        verifier_logic_id=verifier_contract.verifier_logic_id,
        required_claims=tuple(verifier_contract.required_claims),
        client_id=client.client_id,
        client_tenant_id=client.tenant_id,
        allowed_scopes=client.allowed_scopes,
        allowed_audiences=client.allowed_audiences,
    )
    result = await token_exchange_capability.exchange(
        exchange_request,
        context=context,
    )
    return result.to_mapping()


def _audience_values(value: object) -> set[str]:
    if isinstance(value, str):
        return {value} if value else set()
    if isinstance(value, (list, tuple)) and all(
        isinstance(item, str) for item in value
    ):
        return {item for item in value if item}
    return set()


def _scope_value(value: object, *, token_name: str) -> tuple[str | None, set[str]]:
    if value is None or value == '':
        return None, set()
    if not isinstance(value, str):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'invalid {token_name} scope claim',
            },
        )
    normalized = ' '.join(value.split())
    return (normalized or None), set(normalized.split())


def _validate_source_claims(
    claims: dict[str, Any],
    *,
    context: TokenExchangeContext,
    token_name: str,
) -> None:
    missing_claims = tuple(
        claim
        for claim in context.required_claims
        if claims.get(claim) is None or claims.get(claim) == ''
    )
    if missing_claims:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': (
                    f'{token_name} missing required claims: '
                    + ', '.join(missing_claims)
                ),
            },
        )
    if not context.client_tenant_id or claims.get('tid') != context.client_tenant_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, {'error': 'invalid_grant'}
        )
    if claims.get('iss') != context.issuer:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'invalid {token_name} issuer',
            },
        )
    if claims.get('typ') != 'access' or not str(claims.get('sub') or ''):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'invalid {token_name} token type',
            },
        )
    if not _audience_values(claims.get('aud')).intersection(
        context.allowed_audiences
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'invalid {token_name} audience',
            },
        )


def _validate_presented_token_type(value: str | None, *, token_name: str) -> None:
    if value not in SUPPORTED_SUBJECT_TOKEN_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': f'unsupported {token_name}_type',
            },
        )


async def _exchange_token(
    request: TokenExchangeRequest,
    context: TokenExchangeContext,
) -> TokenExchangeResponse:
    """Execute normalized exchange semantics and durable observation."""

    if not context.client_id or not context.allowed_audiences:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            {'error': 'invalid_client', 'error_description': 'authenticated exchange client required'},
        )
    _validate_presented_token_type(
        request.subject_token_type,
        token_name='subject_token',
    )
    jwt = await _get_jwt_coder()
    try:
        subject_claims = await jwt.async_decode(
            request.subject_token,
            cert_thumbprint=context.sender_constraint.certificate_thumbprint,
            verify_exp=True,
            issuer=context.issuer,
            audience=context.allowed_audiences,
        )
    except (InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {'error': 'invalid_request', 'error_description': 'invalid subject_token'},
        ) from exc
    _validate_source_claims(
        subject_claims,
        context=context,
        token_name='subject_token',
    )

    actor_claims: dict[str, Any] | None = None
    if request.actor_token:
        _validate_presented_token_type(
            request.actor_token_type,
            token_name='actor_token',
        )
        try:
            actor_claims = await jwt.async_decode(
                request.actor_token,
                cert_thumbprint=context.sender_constraint.certificate_thumbprint,
                verify_exp=True,
                issuer=context.issuer,
                audience=context.allowed_audiences,
            )
        except (InvalidTokenError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {'error': 'invalid_request', 'error_description': 'invalid actor_token'},
            ) from exc
        _validate_source_claims(
            actor_claims,
            context=context,
            token_name='actor_token',
        )

    try:
        selection = (
            select_resource_indicator(
                list(request.resources),
                audience=request.audience,
            )
            if request.resources
            else None
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {'error': 'invalid_target'}) from exc

    audience = (
        (selection.audience if selection is not None else None)
        or request.audience
        or context.protected_resource_identifier
    )
    if audience not in set(context.allowed_audiences):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {'error': 'invalid_target'},
        )
    if audience not in _audience_values(subject_claims.get('aud')):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_target',
                'error_description': 'target is not authorized by subject_token',
            },
        )

    source_scope, source_scope_values = _scope_value(
        subject_claims.get('scope'),
        token_name='subject_token',
    )
    requested_scope, requested_scope_values = _scope_value(
        request.scope,
        token_name='requested',
    )
    scope = requested_scope if request.scope else source_scope
    effective_scope_values = (
        requested_scope_values if request.scope else source_scope_values
    )
    if not effective_scope_values.issubset(source_scope_values):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_scope',
                'error_description': 'requested scope exceeds subject_token scope',
            },
        )
    if context.allowed_scopes and not effective_scope_values.issubset(
        context.allowed_scopes
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_scope',
                'error_description': 'requested scope exceeds client policy',
            },
        )

    source_actor_claims = (
        subject_claims.get('act')
        if isinstance(subject_claims.get('act'), dict)
        else None
    )
    source_actor = _actor_claim(source_actor_claims)
    actor = _actor_claim(actor_claims) if actor_claims is not None else source_actor
    if actor_claims is not None:
        if source_actor is None or source_actor != actor:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {
                    'error': 'invalid_request',
                    'error_description': 'actor_token is not authorized by subject_token',
                },
            )
        subject_tenant = subject_claims.get('tid')
        actor_tenant = actor_claims.get('tid')
        if (
            subject_tenant is not None
            and actor_tenant is not None
            and str(subject_tenant) != str(actor_tenant)
        ):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                {
                    'error': 'invalid_request',
                    'error_description': 'actor_token tenant does not match subject_token',
                },
            )
    exchange_mode = 'delegation' if actor and actor.get('sub') != str(subject_claims.get('sub') or '') else 'impersonation'
    signed_delegation_grant_id = (
        str(subject_claims.get('delegation_grant_id') or '').strip() or None
    )
    if request.delegation_grant_id and (
        request.delegation_grant_id != signed_delegation_grant_id
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': 'delegation grant is not authorized by subject_token',
            },
        )
    if exchange_mode == 'delegation' and signed_delegation_grant_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            {
                'error': 'invalid_request',
                'error_description': 'delegation grant is required',
            },
        )
    authorization_trace = build_authorization_decision_trace(
        tenant_id=str(subject_claims.get('tid') or ''),
        subject=str(subject_claims.get('sub') or ''),
        issuer=context.issuer,
        audience=audience,
        resource=selection.resource if selection is not None else None,
        scope=scope,
        subject_token_type=request.subject_token_type,
        requested_token_type=str(request.requested_token_type),
        exchange_mode=exchange_mode,
        actor_subject=actor.get('sub') if actor else None,
        source_issuer=str(subject_claims.get('iss') or ''),
        sender_constraint=context.sender_constraint.mechanism,
        verifier_logic_id=context.verifier_logic_id,
        required_claims=context.required_claims,
    )
    delegation_provenance = build_delegation_provenance(
        subject_token=request.subject_token,
        actor_token=request.actor_token,
        subject_claims=subject_claims,
        actor_claims=actor_claims,
        authorization_trace=authorization_trace,
        audience=audience,
        resource=selection.resource if selection is not None else None,
        exchange_mode=exchange_mode,
        sender_constraint=context.sender_constraint.mechanism,
    )
    delegation_grant_id = signed_delegation_grant_id
    delegation_token_linkage: dict[str, Any] | None = None
    if delegation_grant_id:
        delegation_token_linkage = {
            "delegation_grant_id": delegation_grant_id,
            "authorization_trace_id": authorization_trace["decision_key"],
            "delegation_provenance_id": delegation_provenance["lineage_id"],
            "actor_subject": actor.get("sub") if actor else None,
            "subject": str(subject_claims.get("sub") or ""),
            "exchange_mode": exchange_mode,
            "source_token_hash": _hash_token(request.subject_token),
            "actor_token_hash": _hash_token(request.actor_token),
        }
    jwt_kwargs: Dict[str, Any] = {
        'scope': scope,
        'act': actor,
        'subject_token_type': request.subject_token_type,
        'requested_token_type': request.requested_token_type,
        'issuer': context.issuer,
        'audience': audience,
        'exchange_mode': exchange_mode,
        'source_issuer': subject_claims.get('iss'),
        'client_id': context.client_id,
    }
    if context.sender_constraint.confirmation_claim:
        jwt_kwargs['cnf'] = context.sender_constraint.confirmation_claim
    access_token = await jwt.async_sign(
        sub=str(subject_claims.get('sub')),
        tid=str(subject_claims.get('tid')) if subject_claims.get('tid') is not None else None,
        cert_thumbprint=context.sender_constraint.certificate_thumbprint,
        **jwt_kwargs,
    )
    persisted_claims: Dict[str, Any] = {
        'sub': str(subject_claims.get('sub') or ''),
        'tid': str(subject_claims.get('tid')) if subject_claims.get('tid') is not None else None,
        'scope': scope,
        'iss': context.issuer,
        'aud': audience,
        'kind': 'access',
        'requested_token_type': request.requested_token_type,
        'subject_token_type': request.subject_token_type,
        'source_issuer': subject_claims.get('iss'),
        'client_id': context.client_id,
        'exchange_mode': exchange_mode,
        'authorization_trace': authorization_trace,
        'delegation_provenance': delegation_provenance,
    }
    if delegation_token_linkage is not None:
        persisted_claims["delegation_token_linkage"] = delegation_token_linkage
        persisted_claims["delegation_grant_id"] = delegation_grant_id
        delegation_provenance["delegation_grant_id"] = delegation_grant_id
    if actor is not None:
        persisted_claims['act'] = actor
    if context.sender_constraint.confirmation_claim:
        persisted_claims['cnf'] = context.sender_constraint.confirmation_claim
    await upsert_token_record_async(
        access_token,
        persisted_claims,
        token_kind='access',
        token_type_hint='access_token',
    )
    await append_audit_event_async(
        tenant_id=UUID(context.client_tenant_id),
        actor_client_id=UUID(context.client_id),
        event_type='oauth2.token_exchange.issued',
        target_type='token',
        target_id=str(subject_claims.get('sub') or ''),
        details={
            'subject_token_type': request.subject_token_type,
            'requested_token_type': request.requested_token_type,
            'audience': audience,
            'resource': selection.resource if selection is not None else None,
            'resources': list(selection.resources) if selection is not None else [],
            'exchange_mode': exchange_mode,
            'actor_subject': actor.get('sub') if actor else None,
            'subject_issuer': subject_claims.get('iss'),
            'sender_constraint': context.sender_constraint.mechanism,
            'authorization_trace_decision_key': authorization_trace['decision_key'],
            'authorization_trace_request_hash': authorization_trace['request_hash'],
            'delegation_lineage_id': delegation_provenance['lineage_id'],
            'delegation_grant_id': delegation_grant_id,
            'delegation_token_linkage': delegation_token_linkage,
        },
        request_id=authorization_trace['request_hash'],
    )
    return TokenExchangeResponse(
        access_token=access_token,
        issued_token_type=str(request.requested_token_type),
        token_type=context.sender_constraint.token_type,
        scope=scope,
        audience=audience,
        exchange_mode=exchange_mode,
    )


token_exchange_capability = TokenExchangeCapability(_exchange_token)


__all__ = [
    'RFC8693_SPEC_URL',
    'SUPPORTED_REQUESTED_TOKEN_TYPES',
    'TOKEN_EXCHANGE_GRANT_TYPE',
    'TokenExchangeCapability',
    'token_exchange',
    'token_exchange_capability',
]
