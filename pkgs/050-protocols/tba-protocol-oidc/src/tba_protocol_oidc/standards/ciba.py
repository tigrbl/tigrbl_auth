"""OpenID CIBA Core 1.0. A provider instance belongs to one issuer.

Client authentication, identity resolution and JOSE are injected by the host.
Only the trusted authentication-device verifier may call decide().
"""

from __future__ import annotations

import hashlib
import re
import secrets
import time
from threading import RLock

from ._ciba_messages import (
    GRANT,
    HINTS,
    MODES as MODES,
    NO_STORE as NO_STORE,
    REFRESH_CLAIM,
    REQUEST_CLAIM,
    Challenge,
    CibaError,
    Client as Client,
    Transaction as Transaction,
    _Request,
    discovery as discovery,
    endpoint as endpoint,
    form as form,
    https,
    require,
    signed_parameters,
    token_hash,
)
from ._ciba_state import edit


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

    def _edit(self):
        return edit(self)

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
        p = signed_parameters(
            c, params, now, verify_request=self.verify_request, issuer=self.issuer
        )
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
