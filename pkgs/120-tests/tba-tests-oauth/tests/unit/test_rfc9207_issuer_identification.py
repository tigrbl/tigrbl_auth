# noqa: E501
"""Tests for OAuth 2.0 Authorization Server Issuer Identification compliance with RFC 9207.

Excerpt from RFC 9207 §2:

    The authorization server MUST include the 'iss' parameter in the
    authorization response. The client MUST verify that the value matches
    the expected issuer identifier.

The full RFC 9207 specification text is stored in the specs directory to ensure the tests
validate the stated requirements.
"""

from pathlib import Path

import pytest

from tba_auth import RFC9207_SPEC_URL, extract_issuer
from tba_auth.runtime_cfg import settings


@pytest.mark.unit
def test_extract_issuer_valid(monkeypatch):
    monkeypatch.setattr(settings, "enable_rfc9207", True)
    params = {"iss": "https://as.example.com"}
    assert extract_issuer(params, "https://as.example.com") == "https://as.example.com"


@pytest.mark.unit
def test_extract_issuer_mismatch(monkeypatch):
    monkeypatch.setattr(settings, "enable_rfc9207", True)
    params = {"iss": "https://as.example.com"}
    with pytest.raises(ValueError):
        extract_issuer(params, "https://other.example.com")


@pytest.mark.unit
def test_extract_issuer_missing(monkeypatch):
    monkeypatch.setattr(settings, "enable_rfc9207", True)
    with pytest.raises(ValueError):
        extract_issuer({}, "https://as.example.com")


@pytest.mark.unit
def test_extract_issuer_disabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_rfc9207", False)
    with pytest.raises(NotImplementedError):
        extract_issuer({"iss": "https://as.example.com"}, "https://as.example.com")


@pytest.mark.unit
def test_spec_url_constant():
    assert RFC9207_SPEC_URL == "https://www.rfc-editor.org/rfc/rfc9207"


# RFC 9207 full specification text appended for reference
RFC9207_SPEC = (Path(__file__).resolve().parents[1] / "specs" / "rfc9207.txt").read_text(encoding="utf-8")
