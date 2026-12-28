"""In-memory OAuth form and HTTP request fixtures."""

from __future__ import annotations

class _Form(dict):
    def getlist(self, key: str):
        value = self.get(key)
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]


class _FakeRequest:
    def __init__(
        self,
        form_data: dict[str, object] | None = None,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        method: str = "POST",
        url: str = "https://issuer.example/token",
    ) -> None:
        self._form_data = _Form(form_data or {})
        self.headers = headers or {}
        self.body = body or b""
        self.method = method
        self.url = url
        self.scope = {"scheme": "https"}

    async def form(self):
        return self._form_data
