"""CIBA request validation, HTTP binding and relying party transaction."""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from threading import RLock
from urllib.parse import parse_qsl, urlsplit

GRANT = "urn:openid:params:grant-type:ciba"
REQUEST_CLAIM = "urn:openid:params:jwt:claim:auth_req_id"
REFRESH_CLAIM = "urn:openid:params:jwt:claim:rt_hash"
MODES = ("poll", "ping", "push")
HINTS = ("login_hint", "login_hint_token", "id_token_hint")
NO_STORE = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Content-Type": "application/json",
}


class CibaError(ValueError):
    def __init__(self, error):
        self.error = error
        super().__init__(error)


def require(condition, error="invalid_request"):
    if not condition:
        raise CibaError(error)


def https(url):
    require(isinstance(url, str) and url.isascii() and url.isprintable())
    try:
        parsed = urlsplit(url)
        require(parsed.port != 0)
    except ValueError:
        raise CibaError("invalid_request") from None
    require(
        parsed.scheme == "https"
        and parsed.hostname
        and parsed.username is None
        and "#" not in url
        and not any(c.isspace() or c == "\\" for c in url)
    )
    return url


def form(body: bytes):
    require(len(body) <= 65536 and not re.search(rb"%(?![0-9A-Fa-f]{2})", body))
    try:
        pairs = parse_qsl(
            body.decode("utf8"), strict_parsing=True, errors="strict", max_num_fields=64
        )
    except ValueError:
        raise CibaError("invalid_request") from None
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def discovery(issuer):
    return {
        "backchannel_authentication_endpoint": https(
            issuer.rstrip("/") + "/bc-authorize"
        ),
        "backchannel_token_delivery_modes_supported": list(MODES),
        "backchannel_user_code_parameter_supported": False,
    }


@dataclass(frozen=True)
class Client:
    client_id: str
    mode: str
    endpoint: str | None = None
    scopes: frozenset[str] = frozenset({"openid"})
    signing_alg: str | None = None

    def __post_init__(self):
        require(
            self.client_id and self.mode in MODES and "openid" in self.scopes,
            "invalid_client_metadata",
        )
        if self.mode != "poll":
            require(self.endpoint and https(self.endpoint), "invalid_client_metadata")
        if self.signing_alg:
            require(
                self.signing_alg in {"RS256", "PS256", "ES256", "EdDSA"},
                "invalid_client_metadata",
            )

    @classmethod
    def register(cls, client_id, metadata, scopes=frozenset({"openid"})):
        require(
            metadata.get("token_endpoint_auth_method") != "none"
            and not metadata.get("backchannel_user_code_parameter", False),
            "invalid_client_metadata",
        )
        mode = metadata.get("backchannel_token_delivery_mode")
        grants = metadata.get("grant_types", [])
        require(
            isinstance(grants, list) and (mode == "push" or GRANT in grants),
            "invalid_client_metadata",
        )
        return cls(
            client_id,
            mode,
            metadata.get("backchannel_client_notification_endpoint"),
            scopes,
            metadata.get("backchannel_authentication_request_signing_alg"),
        )


@dataclass(frozen=True, repr=False)
class Challenge:
    auth_req_id: str
    client_id: str
    subject: str
    scope: str
    binding_message: str
    acr_values: str
    expires_at: int


@dataclass(repr=False)
class _Request:
    challenge: Challenge
    client: Client
    bearer: str | None
    interval: int
    next_poll: float = 0
    outcome: str = "pending"
    authenticated: int = 0
    lease: str | None = None
    lease_until: float = 0
    device: str | None = None
    transaction: str | None = None
    notified: bool = False
    payload: dict | None = None


def token_hash(value: str) -> str:
    """Left half of SHA-256 for the RS256/PS256/ES256 ID token profile."""
    return (
        base64.urlsafe_b64encode(hashlib.sha256(value.encode("ascii")).digest()[:16])
        .decode()
        .rstrip("=")
    )


def signed_parameters(c, params, now, *, verify_request, issuer):
    # Callback must check the registered signing algorithm and key before returning claims.
    require(c.signing_alg and verify_request and params.get("request"))
    require(
        not (
            set(params)
            & set(
                (
                    *HINTS,
                    "scope",
                    "binding_message",
                    "client_notification_token",
                    "requested_expiry",
                    "acr_values",
                    "user_code",
                )
            )
        )
    )
    p = verify_request(c, params["request"])
    require(
        isinstance(p, dict)
        and p.get("client_id", c.client_id) == c.client_id
        and "request" not in p
    )
    require(p.get("iss") == c.client_id and p.get("aud") in (issuer, [issuer]))
    require(all(type(p.get(k)) is int for k in ("iat", "exp", "nbf")))
    require(
        p["nbf"] <= now < p["exp"]
        and now - 300 <= p["iat"] <= now
        and p["exp"] <= p["iat"] + 300
    )
    require(isinstance(p.get("jti"), str) and p["jti"])
    return p


def endpoint(
    provider, path, *, authorization, body, content_type, authenticate, on_request
):
    """POST carrier for a TLS host. Route other token grants before this adapter."""
    try:
        require(
            content_type.split(";")[0].strip().lower()
            == "application/x-www-form-urlencoded"
        )
        params = form(body)
        client_id = authenticate(authorization, params)
        require(client_id, "invalid_client")
        if path == "/bc-authorize":
            response, challenge = provider.start(client_id, params)
            on_request(challenge)
        else:
            require(path == "/token")
            response = provider.redeem(client_id, params)
        return 200, dict(NO_STORE), response
    except CibaError as exc:
        headers = dict(NO_STORE)
        if exc.error == "invalid_client":
            headers["WWW-Authenticate"] = 'Basic realm="token"'
            return 401, headers, {"error": exc.error}
        return 400, headers, {"error": exc.error}


class Transaction:
    """One relying-party operation. Keep this object on the server, bound to the originating session."""

    def __init__(self, client, issuer, subject, *, verify_id, clock=time.time):
        self.client = client
        self.issuer = https(issuer)
        self.subject = subject
        self.verify_id = verify_id
        self.clock = clock
        self.bearer = secrets.token_urlsafe(32) if client.mode != "poll" else None
        self.ident = None
        self.error = None
        self.notified = False
        self.closed = False
        self._lock = RLock()

    def parameters(self, login_hint, binding_message):
        params = {
            "scope": "openid",
            "login_hint": login_hint,
            "binding_message": binding_message,
        }
        if self.bearer:
            params["client_notification_token"] = self.bearer
        return params

    def accepted(self, response):
        with self._lock:
            require(self.ident is None)
            ident = response.get("auth_req_id")
            expires = response.get("expires_in")
            interval = response.get("interval", 5)
            require(
                isinstance(ident, str)
                and re.fullmatch(r"[A-Za-z0-9._-]{1,1024}", ident)
            )
            require(
                type(expires) is int
                and expires > 0
                and type(interval) is int
                and interval > 0
            )
            self.expires = self.clock() + expires
            self.interval = interval
            self.next_poll = 0
            self.ident = ident

    def _live(self):
        require(self.ident and not self.closed, "invalid_grant")
        require(self.clock() < self.expires, "expired_token")

    def _validate(self, data):
        require(
            isinstance(data, dict)
            and isinstance(data.get("token_type"), str)
            and isinstance(data.get("id_token"), str)
            and isinstance(data.get("access_token"), str)
            and data["access_token"]
            and data.get("token_type", "").lower() == "bearer"
        )
        claims = self.verify_id(data["id_token"])
        now = self.clock()
        require(
            isinstance(claims, dict)
            and all(type(claims.get(k)) in (float, int) for k in ("iat", "exp"))
            and claims.get("iss") == self.issuer
            and claims.get("sub") == self.subject
            and claims.get("aud") in (self.client.client_id, [self.client.client_id])
        )
        require(claims.get("azp", self.client.client_id) == self.client.client_id)
        require(claims["iat"] <= now < claims["exp"])
        if self.client.mode == "push":
            require(claims.get(REQUEST_CLAIM) == self.ident)
            if "refresh_token" in data or REFRESH_CLAIM in claims:
                require(
                    data.get("refresh_token")
                    and claims.get(REFRESH_CLAIM) == token_hash(data["refresh_token"])
                )
        if self.client.mode == "push" or "at_hash" in claims:
            require(claims.get("at_hash") == token_hash(data["access_token"]))
        return claims

    def callback(self, authorization, data):
        """Return verified claims for Push, None for Ping. Reject replay before session creation."""
        with self._lock:
            self._live()
            require(
                self.bearer
                and isinstance(authorization, str)
                and authorization.isascii()
                and secrets.compare_digest("Bearer " + self.bearer, authorization),
                "invalid_token",
            )
            require(
                isinstance(data, dict)
                and data.get("auth_req_id") == self.ident
                and not self.notified
            )
            if self.client.mode == "ping":
                self.notified = True
                return None
            if "error" in data:
                require(
                    data["error"]
                    in ("access_denied", "expired_token", "transaction_failed")
                )
                self.closed = True
                self.error = data["error"]
                return None
            claims = self._validate(data)
            self.closed = True
            return claims

    def exchange(self, post):
        """Use an authenticated token POST and serialize calls, including long polls."""
        with self._lock:
            self._live()
            require(self.client.mode != "push", "unauthorized_client")
            require(
                self.client.mode == "poll" or self.notified, "authorization_pending"
            )
            now = self.clock()
            require(now >= self.next_poll, "slow_down")
            self.next_poll = now + self.interval
            response = post({"grant_type": GRANT, "auth_req_id": self.ident})
            self._live()
            if "error" in response:
                error = response["error"]
                if error == "slow_down":
                    self.interval += 5
                    self.next_poll = now + self.interval
                elif error != "authorization_pending":
                    self.closed = True
                raise CibaError(error)
            self.closed = True
            return self._validate(response)
