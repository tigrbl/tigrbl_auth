"""Relying party browser policies, callback verification and discovery clients."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from hmac import compare_digest
from typing import Any
from urllib.parse import parse_qs, urlparse

from tba_contracts_identity.protocols import BrowserStoragePolicy
from tba_contracts_identity.rp import (
    RPConfiguration,
    RPSession,
)

from .errors import RPError
from .public_client import https_url


def authorization_options(
    intent: str = "ordinary", acr_values: str | None = None
) -> dict[str, str]:
    """Translate a login intent into controlled authorization parameters."""
    if intent not in ("ordinary", "interactive", "step_up"):
        raise RPError("invalid login intent")
    if intent == "step_up":
        if (
            not isinstance(acr_values, str)
            or not acr_values.split()
            or len(acr_values) > 512
        ):
            raise RPError("step-up requires requested assurance values")
        return {"prompt": "login", "acr_values": acr_values}
    if acr_values is not None:
        raise RPError("requested assurance values require step-up")
    return {"prompt": "login"} if intent == "interactive" else {}


def resolve_end_session_endpoint(
    metadata: Mapping[str, Any], issuer: str
) -> str | None:
    """Resolve an advertised end-session endpoint on the configured issuer origin."""
    expected = urlparse(https_url(issuer, "issuer"))
    if "?" in issuer or metadata.get("issuer") != issuer:
        raise RPError("issuer metadata mismatch")
    value = metadata.get("end_session_endpoint")
    if value is None:
        return None
    endpoint = https_url(value, "end_session_endpoint")
    actual = urlparse(endpoint)
    actual_port = 443 if actual.port is None else actual.port
    expected_port = 443 if expected.port is None else expected.port
    if "?" in endpoint or (actual.hostname, actual_port) != (
        expected.hostname,
        expected_port,
    ):
        raise RPError(
            "end_session_endpoint must belong to the configured issuer origin"
        )
    return endpoint


def validate_logout_return(url: str, registered: str, expected_state: str) -> bool:
    """Validate a return before the host atomically consumes browser-bound state."""
    if not expected_state or not expected_state.isascii() or len(expected_state) > 512:
        return False
    try:
        actual = urlparse(https_url(url, "logout return"))
        expected = urlparse(https_url(registered, "post-logout redirect URI"))
        query = parse_qs(actual.query, keep_blank_values=True, max_num_fields=64)
        fixed = parse_qs(expected.query, keep_blank_values=True, max_num_fields=64)
    except (RPError, ValueError):
        return False
    state = query.pop("state", [])
    return (
        url.partition("?")[0] == registered.partition("?")[0]
        and query == fixed
        and len(state) == 1
        and state[0].isascii()
        and compare_digest(state[0], expected_state)
    )


JsonGetter = Callable[[str], Awaitable[Mapping[str, Any]]]
FormPoster = Callable[[str, Mapping[str, str]], Awaitable[Mapping[str, Any]]]


class BrowserMemorySession:
    def __init__(
        self,
        *,
        policy: BrowserStoragePolicy = BrowserStoragePolicy.MEMORY_ONLY,
        client_secret: str | None = None,
    ) -> None:
        if client_secret is not None:
            raise RPError("browser RP sessions must not contain a client secret")
        self.policy = BrowserStoragePolicy(policy)
        self._session: RPSession | None = None

    def set(self, session: RPSession) -> None:
        self._session = session

    def get(self) -> RPSession | None:
        return self._session

    def clear(self) -> None:
        self._session = None


def assert_browser_no_client_secret(config: RPConfiguration) -> None:
    if config.client_secret is not None:
        raise RPError("browser RP configuration must not include a client secret")


def validate_browser_storage_policy(
    policy: BrowserStoragePolicy | str,
) -> BrowserStoragePolicy:
    selected = BrowserStoragePolicy(policy)
    if selected is BrowserStoragePolicy.LOCAL_STORAGE:
        raise RPError("browser RP tokens must not be persisted in localStorage")
    return selected


class JwksCache:
    def __init__(self) -> None:
        self._keys: dict[str, Mapping[str, Any]] = {}

    def put(self, jwks: Mapping[str, Any]) -> None:
        for key in jwks.get("keys", []):
            kid = key.get("kid")
            if kid:
                self._keys[str(kid)] = dict(key)

    def get(self, kid: str) -> Mapping[str, Any]:
        try:
            return self._keys[kid]
        except KeyError as exc:
            raise RPError("unknown JWKS key") from exc


class DiscoveryClient:
    def __init__(self, fetch: Callable[[str], Mapping[str, Any]]) -> None:
        self.fetch = fetch

    def discover(self, issuer: str) -> Mapping[str, Any]:
        metadata = dict(
            self.fetch(issuer.rstrip("/") + "/.well-known/openid-configuration")
        )
        if metadata.get("issuer", "").rstrip("/") != issuer.rstrip("/"):
            raise RPError("issuer metadata mismatch")
        required = (
            "authorization_endpoint",
            "token_endpoint",
            "jwks_uri",
            "userinfo_endpoint",
        )
        missing = [name for name in required if not metadata.get(name)]
        if missing:
            raise RPError(
                f"issuer metadata missing required endpoints: {', '.join(missing)}"
            )
        return metadata


class UserInfoClient:
    def __init__(self, fetch: Callable[[str, str], Mapping[str, Any]]) -> None:
        self.fetch = fetch

    def get(self, endpoint: str, access_token: str) -> Mapping[str, Any]:
        if not access_token:
            raise RPError("access token is required for UserInfo")
        return dict(self.fetch(endpoint, access_token))


def validate_id_token_claims(
    claims: Mapping[str, Any], *, issuer: str, audience: str, nonce: str
) -> Mapping[str, Any]:
    if str(claims.get("iss", "")).rstrip("/") != issuer.rstrip("/"):
        raise RPError("ID token issuer mismatch")
    aud = claims.get("aud", ())
    audiences = {aud} if isinstance(aud, str) else set(aud)
    if audience not in audiences:
        raise RPError("ID token audience mismatch")
    if claims.get("nonce") != nonce:
        raise RPError("ID token nonce mismatch")
    if int(claims.get("exp", 0)) <= 0:
        raise RPError("ID token expiry is required")
    return dict(claims)


@dataclass(frozen=True, slots=True)
class VerifiedExternalIdentity:
    subject: str
    issuer: str
    claims: Mapping[str, Any]
    userinfo: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class VerifiedCallback:
    identity: VerifiedExternalIdentity
    session: RPSession


def verify_id_token(
    token: str,
    *,
    verifier: Callable[[str], Mapping[str, Any]],
    issuer: str,
    audience: str,
    nonce: str,
    now: int,
    userinfo: Mapping[str, Any] | None = None,
    maximum_age: int | None = None,
) -> VerifiedExternalIdentity:
    """Verify signature through the injected JOSE boundary, then enforce OIDC claims."""
    claims = dict(verifier(token))
    validate_id_token_claims(claims, issuer=issuer, audience=audience, nonce=nonce)
    if not claims.get("sub"):
        raise RPError("ID token subject is required")
    if int(claims.get("exp", 0)) <= now:
        raise RPError("ID token has expired")
    if int(claims.get("iat", now)) > now:
        raise RPError("ID token was issued in the future")
    if int(claims.get("nbf", now)) > now:
        raise RPError("ID token is not active yet")
    if maximum_age is not None:
        if "auth_time" not in claims:
            raise RPError("ID token authentication time is required")
        if now - int(claims["auth_time"]) > maximum_age:
            raise RPError("ID token authentication is too old")
    audiences = claims.get("aud", ())
    if (
        not isinstance(audiences, str)
        and len(tuple(audiences)) > 1
        and claims.get("azp") != audience
    ):
        raise RPError("ID token authorized party mismatch")
    if userinfo is not None and userinfo.get("sub") != claims["sub"]:
        raise RPError("UserInfo subject does not match ID token subject")
    return VerifiedExternalIdentity(
        str(claims["sub"]),
        str(claims["iss"]),
        claims,
        dict(userinfo) if userinfo is not None else None,
    )
