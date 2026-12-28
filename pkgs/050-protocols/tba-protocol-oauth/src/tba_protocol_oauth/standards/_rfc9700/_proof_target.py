"""Canonical HTTP request URI for DPoP."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit


def _proof_target(request: Any) -> str:
    """Use the HTTP request URI without query or fragment for RFC 9449."""
    url = urlsplit(str(getattr(request, "url", "")))
    if url.scheme in {"https", "http"} and url.netloc:
        return urlunsplit((url.scheme, url.netloc, url.path, "", ""))
    scope = getattr(request, "scope", {}) or {}
    scheme = scope.get("scheme")
    server = scope.get("server")
    if url.netloc or scheme not in {"https", "http"} or not server:
        raise ValueError("absolute DPoP request URI required")
    host, port = server
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    if port and port != (443 if scheme == "https" else 80):
        host = f"{host}:{port}"
    return urlunsplit((scheme, host, url.path, "", ""))
