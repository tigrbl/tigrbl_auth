from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import AsyncMock

import pytest

import tba_server_identity.token_exchange_runtime as token_exchange_mod

from tba_contracts_identity.oauth.exchange import (
    TokenExchangeContext,
    TokenExchangeRequest,
    TokenExchangeSenderConstraint,
)


from tba_tests_identity.exchange_requests import (
    _FakeRequest,
    _FakeDeployment,
    _FakeSenderConstraint,
)


def _authenticated_exchange_client():
    return token_exchange_mod._AuthenticatedExchangeClient(
        client_id='60000000-0000-4000-8000-000000000001',
        tenant_id='60000000-0000-4000-8000-000000000002',
        allowed_scopes=('read', 'write'),
        allowed_audiences=('https://rs.example',),
    )


def _exchange_context() -> TokenExchangeContext:
    return TokenExchangeContext(
        issuer='https://issuer.example/tenants/test',
        protected_resource_identifier='https://rs.example',
        sender_constraint=TokenExchangeSenderConstraint(
            mechanism='none',
            token_type='Bearer',
        ),
        verifier_logic_id='protected-resource-verifier',
        required_claims=('sub', 'iss', 'aud'),
        client_id='60000000-0000-4000-8000-000000000001',
        client_tenant_id='60000000-0000-4000-8000-000000000002',
        allowed_scopes=('read', 'write'),
        allowed_audiences=('https://rs.example',),
    )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_token_exchange_requires_authenticated_client() -> None:
    request = _FakeRequest(body=b'')

    with pytest.raises(token_exchange_mod.HTTPException) as excinfo:
        await token_exchange_mod._authenticate_exchange_client(
            request=request,
            db=object(),
            data={},
            deployment=_FakeDeployment(),
        )

    assert excinfo.value.status_code == 401
    assert excinfo.value.detail['error'] == 'invalid_client'


@pytest.mark.asyncio
@pytest.mark.unit
async def test_token_exchange_accepts_authorized_registered_client(
    monkeypatch,
) -> None:
    client = SimpleNamespace(
        id='client-1',
        tenant_id='tenant-1',
        grant_types=token_exchange_mod.TOKEN_EXCHANGE_GRANT_TYPE,
    )
    registration = SimpleNamespace(
        disabled_at=None,
        registration_metadata={
            'token_endpoint_auth_method': 'client_secret_basic',
            'scope': 'read write',
        },
    )

    async def _load_client(db, client_id):
        return client, registration

    monkeypatch.setattr(token_exchange_mod._token_endpoint, '_load_client', _load_client)
    monkeypatch.setattr(
        token_exchange_mod._token_endpoint.client_secret_authentication,
        'verify_client_record',
        lambda record, secret: SimpleNamespace(authenticated=secret == 'secret'),
    )
    encoded = token_exchange_mod._token_endpoint.base64.b64encode(
        b'client-1:secret'
    ).decode('ascii')
    request = _FakeRequest(headers={'Authorization': f'Basic {encoded}'})
    deployment = SimpleNamespace(
        profile='baseline',
        flags={},
        issuer='https://issuer.example/tenants/test',
        protected_resource_identifier='https://rs.example',
        flag_enabled=lambda name: name == 'enable_rfc8693',
    )

    result = await token_exchange_mod._authenticate_exchange_client(
        request=request,
        db=object(),
        data={},
        deployment=deployment,
    )

    assert result.client_id == 'client-1'
    assert result.allowed_scopes == ('read', 'write')
    assert result.allowed_audiences == ('https://rs.example',)


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize(
    ('scope', 'audience', 'expected_error'),
    (
        ('read admin', 'https://rs.example', 'invalid_scope'),
        ('read', 'https://other.example', 'invalid_target'),
    ),
)
async def test_token_exchange_rejects_authority_escalation(
    monkeypatch,
    scope: str,
    audience: str,
    expected_error: str,
) -> None:
    class _JWT:
        async def async_decode(self, token, **kwargs):
            return {
                'sub': 'user-1',
                'tid': '60000000-0000-4000-8000-000000000002',
                'iss': 'https://issuer.example/tenants/test',
                'aud': 'https://rs.example',
                'typ': 'access',
                'scope': 'read write',
            }

    monkeypatch.setattr(token_exchange_mod, '_jwt_coder', _JWT())
    exchange_request = TokenExchangeRequest(
        subject_token='subject-token',
        subject_token_type='urn:ietf:params:oauth:token-type:access_token',
        audience=audience,
        scope=scope,
        requested_token_type='access_token',
    )

    with pytest.raises(token_exchange_mod.HTTPException) as excinfo:
        await token_exchange_mod._exchange_token(
            exchange_request,
            _exchange_context(),
        )

    assert excinfo.value.detail['error'] == expected_error


@pytest.mark.asyncio
@pytest.mark.unit
async def test_token_exchange_preserves_authorized_downscope(monkeypatch) -> None:
    observed: dict[str, object] = {}

    class _JWT:
        async def async_decode(self, token, **kwargs):
            observed['decode'] = kwargs
            return {
                'sub': 'user-1',
                'tid': '60000000-0000-4000-8000-000000000002',
                'iss': 'https://issuer.example/tenants/test',
                'aud': 'https://rs.example',
                'typ': 'access',
                'scope': 'read write',
            }

        async def async_sign(self, **kwargs):
            observed['sign'] = kwargs
            return 'access-token'

    async def _persist(*args, **kwargs):
        return 'token-digest'

    async def _audit(**kwargs):
        return None

    monkeypatch.setattr(token_exchange_mod, '_jwt_coder', _JWT())
    monkeypatch.setattr(token_exchange_mod, 'upsert_token_record_async', _persist)
    monkeypatch.setattr(token_exchange_mod, 'append_audit_event_async', _audit)
    response = await token_exchange_mod._exchange_token(
        TokenExchangeRequest(
            subject_token='subject-token',
            subject_token_type='urn:ietf:params:oauth:token-type:access_token',
            audience='https://rs.example',
            scope='read',
            requested_token_type='access_token',
        ),
        _exchange_context(),
    )

    assert observed['decode'] == {
        'cert_thumbprint': None,
        'verify_exp': True,
        'issuer': 'https://issuer.example/tenants/test',
        'audience': ('https://rs.example',),
    }
    assert observed['sign']['scope'] == 'read'
    assert observed['sign']['audience'] == 'https://rs.example'
    assert observed['sign']['client_id'] == _exchange_context().client_id
    assert response.scope == 'read'


@pytest.mark.asyncio
@pytest.mark.unit
async def test_token_exchange_runtime_rejects_conflicting_target(monkeypatch) -> None:
    monkeypatch.setattr(token_exchange_mod, 'deployment_from_request', lambda request, settings: _FakeDeployment())
    monkeypatch.setattr(token_exchange_mod, 'validate_sender_constraint_async', AsyncMock(return_value=_FakeSenderConstraint()))

    async def _authenticate(**kwargs):
        return _authenticated_exchange_client()

    monkeypatch.setattr(token_exchange_mod, '_authenticate_exchange_client', _authenticate)

    class _JWT:
        async def async_decode(self, token, **kwargs):
            return {
                'sub': 'user-1',
                'tid': '60000000-0000-4000-8000-000000000002',
                'iss': 'https://issuer.example/tenants/test',
                'aud': 'https://rs.example',
                'typ': 'access',
            }

        async def async_sign(self, **kwargs):
            return 'access-token'

    monkeypatch.setattr(token_exchange_mod, '_jwt_coder', lambda: _JWT())
    request = _FakeRequest(
        body=urlencode(
            {
                'grant_type': token_exchange_mod.TOKEN_EXCHANGE_GRANT_TYPE,
                'subject_token': 'subject-token',
                'subject_token_type': 'urn:ietf:params:oauth:token-type:access_token',
                'audience': 'https://aud.example',
                'resource': 'https://rs.example',
            }
        ).encode('utf-8')
    )
    with pytest.raises(token_exchange_mod.HTTPException) as excinfo:
        await token_exchange_mod.token_exchange(request=request, db=object())
    assert excinfo.value.detail['error'] == 'invalid_target'


@pytest.mark.asyncio
@pytest.mark.unit
async def test_token_exchange_runtime_emits_lineage_audit(monkeypatch) -> None:
    monkeypatch.setattr(token_exchange_mod, 'deployment_from_request', lambda request, settings: _FakeDeployment())
    monkeypatch.setattr(token_exchange_mod, 'validate_sender_constraint_async', AsyncMock(return_value=_FakeSenderConstraint()))
    monkeypatch.setattr(
        token_exchange_mod,
        'build_protected_resource_verifier_contract',
        lambda deployment: SimpleNamespace(verifier_logic_id='protected-resource-verifier', required_claims=('sub', 'iss', 'aud')),
    )
    captured = {}

    async def _authenticate(**kwargs):
        return _authenticated_exchange_client()

    async def _audit(**kwargs):
        captured.update(kwargs)

    async def _persist_token(*args, **kwargs):
        return "token-digest"

    class _JWT:
        async def async_decode(self, token, **kwargs):
            if token == 'actor-token':
                return {
                    'sub': 'actor-1',
                    'tid': '60000000-0000-4000-8000-000000000002',
                    'iss': 'https://issuer.example/tenants/test',
                    'aud': 'https://rs.example',
                    'typ': 'access',
                }
            return {
                'sub': 'user-1',
                'tid': '60000000-0000-4000-8000-000000000002',
                'iss': 'https://issuer.example/tenants/test',
                'aud': 'https://rs.example',
                'typ': 'access',
                'scope': 'read',
                'act': {'sub': 'actor-1'},
                'delegation_grant_id': 'grant-1',
            }

        async def async_sign(self, **kwargs):
            return 'access-token'

    monkeypatch.setattr(token_exchange_mod, '_jwt_coder', lambda: _JWT())
    monkeypatch.setattr(token_exchange_mod, '_authenticate_exchange_client', _authenticate)
    monkeypatch.setattr(token_exchange_mod, 'append_audit_event_async', _audit)
    monkeypatch.setattr(token_exchange_mod, 'upsert_token_record_async', _persist_token)
    request = _FakeRequest(
        body=urlencode(
            {
                'grant_type': token_exchange_mod.TOKEN_EXCHANGE_GRANT_TYPE,
                'subject_token': 'subject-token',
                'subject_token_type': 'urn:ietf:params:oauth:token-type:access_token',
                'actor_token': 'actor-token',
                'actor_token_type': 'urn:ietf:params:oauth:token-type:access_token',
                'requested_token_type': 'access_token',
                'audience': 'https://rs.example',
                'resource': 'https://rs.example',
                'delegation_grant_id': 'grant-1',
            }
        ).encode('utf-8')
    )
    response = await token_exchange_mod.token_exchange(request=request, db=object())
    assert response['access_token'] == 'access-token'
    assert response['exchange_mode'] == 'delegation'
    assert captured['event_type'] == 'oauth2.token_exchange.issued'
    assert captured['details']['exchange_mode'] == 'delegation'
    assert captured['details']['resource'] == 'https://rs.example'
    assert captured['details']['audience'] == 'https://rs.example'
    assert captured['details']['authorization_trace_decision_key']
    assert captured['details']['delegation_lineage_id']
