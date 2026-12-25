"""OpenID CIBA Core 1.0. A provider instance belongs to one issuer.

Client authentication, identity resolution and JOSE are injected by the host.
Only the trusted authentication-device verifier may call decide().
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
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


class Provider:
    """Issuer-scoped decisions, redemptions and callback claims."""

    def __init__(
        self,
        issuer,
        clients,
        *,
        resolve,
        issue_access,
        sign_id,
        verify_request=None,
        clock=time.time,
        ttl=120,
        interval=5,
        capacity=4096,
        store=None,
        route_devices=False,
    ):
        self.issuer = https(issuer)
        clients = tuple(clients)
        self.clients = {c.client_id: c for c in clients}
        require(len(clients) == len(self.clients), "invalid_client_metadata")
        require(ttl > 0 and interval > 0 and capacity > 0)
        self.resolve = resolve
        self.issue_access = issue_access
        self.sign_id = sign_id
        self.verify_request = verify_request
        self.clock = clock
        self.ttl = ttl
        self.interval = interval
        self.capacity = capacity
        self._lock = RLock()
        self._requests = {}
        self._replays = {}
        self.store = store
        self.route_devices = route_devices
        self._devices = {}

    @contextmanager
    def _edit(self):
        with self._lock:
            if self.store is None:
                yield
                return
            error = None
            with self.store.edit("ciba:v1:" + self.issuer) as state:
                self._requests = {}
                for item in state.get("requests", []):
                    ch = Challenge(**item.pop("challenge"))
                    client = item.pop("client")
                    client["scopes"] = frozenset(client["scopes"])
                    self._requests[ch.auth_req_id] = _Request(
                        ch, Client(**client), **item
                    )
                self._replays = {(c, j): exp for c, j, exp in state.get("replays", [])}
                self._devices = state.get("devices", {})
                try:
                    yield
                except CibaError as exc:
                    # Pending, slow_down and denial are committed protocol transitions.
                    error = exc
                rows = []
                for r in self._requests.values():
                    row = asdict(r)
                    row["client"]["scopes"] = sorted(r.client.scopes)
                    rows.append(row)
                state.update(
                    requests=rows,
                    devices=self._devices,
                    replays=[[c, j, exp] for (c, j), exp in self._replays.items()],
                )
            if error is not None:
                raise error

    @staticmethod
    def _digest(token):
        require(
            isinstance(token, str) and token.isascii() and len(token) == 43,
            "invalid_token",
        )
        return hashlib.sha256(token.encode()).hexdigest()

    def enroll(self, subject, credential_id, clients, *, expires_at):
        """Trusted provisioning after verification. Return the device bearer once."""
        clients = sorted(set(clients))
        require(
            self.route_devices
            and subject
            and credential_id
            and clients
            and set(clients) <= self.clients.keys()
            and expires_at > self.clock()
        )
        token = secrets.token_urlsafe(32)
        with self._edit():
            self._devices = {
                k: d for k, d in self._devices.items() if d["expires"] > self.clock()
            }
            require(len(self._devices) < self.capacity, "temporarily_unavailable")
            require(
                not any(
                    d["subject"] == subject and set(clients).intersection(d["clients"])
                    for d in self._devices.values()
                ),
                "ambiguous_device",
            )
            self._devices[self._digest(token)] = dict(
                subject=subject,
                credential=credential_id,
                clients=clients,
                expires=expires_at,
            )
        return token

    def revoke(self, token):
        with self._edit():
            self._devices.pop(self._digest(token), None)

    def _device(self, token):
        key = self._digest(token)
        d = self._devices.get(key)
        require(
            self.route_devices and d and d["expires"] > self.clock(), "invalid_token"
        )
        return key, d

    def inbox(self, token):
        """Trusted host projection. Never send the CIBA grant identifier to the device."""
        with self._edit():
            key, _ = self._device(token)
            return [
                (r.transaction, r.challenge)
                for r in self._requests.values()
                if r.device == key
                and r.outcome == "pending"
                and self.clients.get(r.client.client_id) == r.client
                and r.challenge.expires_at > self.clock()
            ]

    def complete(self, token, transaction, verify):
        """Verifier authenticates a decision bound to this device, transaction and context."""
        with self._edit():
            key, d = self._device(token)
            r = next(
                (
                    r
                    for r in self._requests.values()
                    if r.device == key and r.transaction == transaction
                ),
                None,
            )
            require(r and r.outcome == "pending", "invalid_grant")
            ch = self._lookup(r.challenge.auth_req_id).challenge
            require(
                ch.subject == d["subject"] and ch.client_id in d["clients"],
                "access_denied",
            )
            approved = verify(ch, transaction, d["credential"])
            require(type(approved) is bool, "access_denied")
            self._device(token)
            self._lookup(ch.auth_req_id)
            r.authenticated = int(self.clock())
            r.outcome = "approved" if approved else "access_denied"
            return ch

    def notifications(self):
        """Outstanding callbacks, including abandoned attempts after their lease."""
        with self._edit():
            now = self.clock()
            return [
                k
                for k, r in self._requests.items()
                if r.client.mode != "poll"
                and r.outcome in ("approved", "access_denied")
                and not r.notified
                and r.lease_until <= now < r.challenge.expires_at
                and self.clients.get(r.client.client_id) == r.client
            ]

    def _client(self, authenticated, params):
        client = self.clients.get(authenticated)
        require(
            client and params.get("client_id", authenticated) == authenticated,
            "invalid_client",
        )
        return client

    def _signed(self, c, params, now):
        # Callback must check the registered signing algorithm and key before returning claims.
        require(c.signing_alg and self.verify_request and params.get("request"))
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
        p = self.verify_request(c, params["request"])
        require(
            isinstance(p, dict)
            and p.get("client_id", c.client_id) == c.client_id
            and "request" not in p
        )
        require(
            p.get("iss") == c.client_id and p.get("aud") in (self.issuer, [self.issuer])
        )
        require(all(type(p.get(k)) is int for k in ("iat", "exp", "nbf")))
        require(
            p["nbf"] <= now < p["exp"]
            and now - 300 <= p["iat"] <= now
            and p["exp"] <= p["iat"] + 300
        )
        require(isinstance(p.get("jti"), str) and p["jti"])
        key = (c.client_id, p["jti"])
        with self._edit():
            self._replays = {k: v for k, v in self._replays.items() if v > now}
            require(key not in self._replays and len(self._replays) < self.capacity)
            self._replays[key] = p["exp"]
        return p

    def start(self, authenticated, params):
        """Accept a validated confidential client identity, never a raw form client_id."""
        c = self._client(authenticated, params)
        now = int(self.clock())
        if c.signing_alg or "request" in params:
            params = self._signed(c, params, now)
        hints = [k for k in HINTS if k in params]
        require(
            len(hints) == 1 and isinstance(params[hints[0]], str) and params[hints[0]]
        )
        scope = params.get("scope", "")
        require(
            isinstance(scope, str)
            and "openid" in scope.split(" ")
            and set(scope.split(" ")) <= c.scopes,
            "invalid_scope",
        )
        binding = params.get("binding_message", "")
        require(
            isinstance(binding, str)
            and len(binding) <= 64
            and (not binding or binding.isascii() and binding.isprintable()),
            "invalid_binding_message",
        )
        require("user_code" not in params, "invalid_user_code")
        acr = params.get("acr_values", "")
        require(isinstance(acr, str))
        expiry = str(params.get("requested_expiry", self.ttl))
        require(re.fullmatch("[1-9][0-9]{0,9}", expiry))
        lifetime = min(int(expiry), self.ttl)
        bearer = params.get("client_notification_token")
        if c.mode != "poll":
            require(
                isinstance(bearer, str)
                and 22 <= len(bearer) <= 1024
                and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", bearer)
            )
        else:
            require(bearer is None)
        subject = self.resolve(c, hints[0], params[hints[0]])
        require(isinstance(subject, str) and subject, "unknown_user_id")
        ident = secrets.token_urlsafe(32)
        challenge = Challenge(
            ident, c.client_id, subject, scope, binding, acr, now + lifetime
        )
        with self._edit():
            self._requests = {
                k: r
                for k, r in self._requests.items()
                if r.challenge.expires_at + self.ttl > now
            }
            require(len(self._requests) < self.capacity, "temporarily_unavailable")
            r = _Request(challenge, c, bearer, self.interval)
            if self.route_devices:
                r.device = next(
                    (
                        key
                        for key, d in self._devices.items()
                        if d["subject"] == subject
                        and c.client_id in d["clients"]
                        and d["expires"] > self.clock()
                    ),
                    None,
                )
                require(r.device, "unknown_user_id")
                r.transaction = secrets.token_urlsafe(32)
            self._requests[ident] = r
        response = {"auth_req_id": ident, "expires_in": lifetime}
        if c.mode != "push":
            response["interval"] = self.interval
        return response, challenge

    def _lookup(self, ident, client=None):
        r = self._requests.get(ident)
        require(r and (client is None or r.client == client), "invalid_grant")
        require(self.clients.get(r.client.client_id) == r.client, "invalid_grant")
        require(r.outcome != "consumed", "invalid_grant")
        require(self.clock() < r.challenge.expires_at, "expired_token")
        return r

    def decide(self, challenge, *, verified_subject, approved):
        """Host supplies a verified, transaction-bound authentication and consent decision."""
        with self._edit():
            r = self._lookup(challenge.auth_req_id)
            require(
                r.device is None
                and r.challenge == challenge
                and r.outcome == "pending"
                and type(approved) is bool,
                "invalid_grant",
            )
            require(verified_subject == challenge.subject, "access_denied")
            r.authenticated = int(self.clock())
            r.outcome = "approved" if approved else "access_denied"

    def _tokens(self, r):
        ch = r.challenge
        now = int(self.clock())
        issued = self.issue_access(ch)
        access = issued["access_token"]
        claims = {
            "iss": self.issuer,
            "sub": ch.subject,
            "aud": ch.client_id,
            "iat": now,
            "exp": now + 300,
            "auth_time": r.authenticated,
            "at_hash": token_hash(access),
        }
        if r.client.mode == "push":
            claims[REQUEST_CLAIM] = ch.auth_req_id
            if "refresh_token" in issued:
                claims[REFRESH_CLAIM] = token_hash(issued["refresh_token"])
        return {**issued, "token_type": "Bearer", "id_token": self.sign_id(claims)}

    def redeem(self, authenticated, params):
        c = self._client(authenticated, params)
        require(params.get("grant_type") == GRANT, "unsupported_grant_type")
        require(c.mode != "push", "unauthorized_client")
        require(isinstance(params.get("auth_req_id"), str) and params["auth_req_id"])
        with self._edit():
            r = self._lookup(params["auth_req_id"], c)
            now = self.clock()
            if now < r.next_poll:
                r.interval += 5
                r.next_poll = now + r.interval
                raise CibaError("slow_down")
            r.next_poll = now + r.interval
            require(r.outcome != "pending", "authorization_pending")
            if r.outcome == "access_denied":
                r.outcome = "consumed"
                raise CibaError("access_denied")
            tokens = self._tokens(r)
            r.outcome = "consumed"
            r.bearer = None
            return tokens

    def notify(self, ident, send):
        """Send to the registered HTTPS callback only. Retry the same payload on transport failure."""
        with self._edit():
            r = self._lookup(ident)
            require(
                r.client.mode != "poll"
                and r.outcome != "pending"
                and r.lease_until <= self.clock()
                and not r.notified,
                "invalid_grant",
            )
            if r.payload is None:
                body = {}
                if r.client.mode == "push":
                    body = (
                        self._tokens(r)
                        if r.outcome == "approved"
                        else {"error": "access_denied"}
                    )
                r.payload = {**body, "auth_req_id": ident}
            r.lease = lease = secrets.token_urlsafe()
            r.lease_until = self.clock() + 30
            bearer = r.bearer
            payload = dict(r.payload)
        status = None
        try:
            status = send(
                r.client.endpoint,
                {
                    "Authorization": "Bearer " + bearer,
                    "Content-Type": "application/json",
                },
                payload,
            )
            return status
        finally:
            with self._edit():
                current = self._requests.get(ident)
                if current and current.lease == lease:
                    current.lease = None
                    current.lease_until = 0
                    if status is not None and (
                        status in (200, 204) or 300 <= status < 500
                    ):
                        current.notified = True
                        current.bearer = current.payload = None
                        if current.client.mode == "push":
                            current.outcome = "consumed"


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
