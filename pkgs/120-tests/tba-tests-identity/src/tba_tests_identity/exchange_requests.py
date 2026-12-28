"""Request and policy fixtures for exchange and device grants."""

from tba_tests_identity.oauth_requests import (
    _Form,
)


class _FakeRequest:
    url = "https://issuer.example/token/exchange"

    def __init__(self, form_data: dict[str, object] | None = None, *, headers: dict[str, str] | None = None, body: bytes | None = None):
        self._form_data = _Form(form_data or {})
        self.headers = headers or {}
        self.body = body or b''

    async def form(self):
        return self._form_data


class _FakeDeployment:
    profile = "baseline"
    flags = {}
    issuer = 'https://issuer.example/tenants/test'
    protected_resource_identifier = 'https://rs.example'

    def flag_enabled(self, flag: str) -> bool:
        return True


class _FakeSenderConstraint:
    confirmation_claim = None
    cert_thumbprint = None
    token_type = 'bearer'
    mechanism = 'none'
