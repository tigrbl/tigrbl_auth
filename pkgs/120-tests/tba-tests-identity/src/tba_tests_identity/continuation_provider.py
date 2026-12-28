"""Synthetic provider with a controllable clock and SQLite continuation store."""

from __future__ import annotations

import pickle
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


from tba_runtime_hosted_authorization_continuation import (
    AuthenticationEvidence,
    ContinuationRequirements,
    HostedAuthorizationContinuation,
    ValidatedAuthorizationRequest,
)


class _SqliteContinuations:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE flow (id TEXT PRIMARY KEY, payload BLOB NOT NULL, "
                "expires REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0)"
            )

    def create(self, record):
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO flow (id, payload, expires) VALUES (?, ?, ?)",
                (record.flow_id, pickle.dumps(record), record.expires_at.timestamp()),
            )

    def get(self, flow_id):
        with sqlite3.connect(self.path) as db:
            result = db.execute(
                "SELECT payload FROM flow WHERE id = ? AND consumed = 0", (flow_id,)
            ).fetchone()
        return pickle.loads(result[0]) if result else None

    def consume(self, record, *, now):
        with sqlite3.connect(self.path) as db:
            row = db.execute(
                "SELECT payload FROM flow WHERE id = ? AND consumed = 0",
                (record.flow_id,),
            ).fetchone()
            if row is None or pickle.loads(row[0]) != record:
                return False

            # Match the stored bytes: equal records can pickle frozensets differently.
            return (
                db.execute(
                    "UPDATE flow SET consumed = 1 "
                    "WHERE id = ? AND payload = ? AND consumed = 0 AND expires > ?",
                    (record.flow_id, row[0], now.timestamp()),
                ).rowcount
                == 1
            )


@dataclass
class _Clock:
    now: datetime = datetime(2026, 1, 2, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class _SyntheticProvider:
    issuer = "https://issuer.test"
    client = "synthetic-client"
    callback = "https://relying.test/callback?profile=original"
    restart = "https://relying.test/fresh-sign-in"
    browser = "secret-browser-transaction"

    def __init__(self, tmp_path, *, tenant_id=None, recovery_window=timedelta()):
        self.clock = _Clock()
        self.tenant_id = tenant_id
        self.store = _SqliteContinuations(tmp_path / "continuation.db")
        self.runtime = HostedAuthorizationContinuation(
            self.store, clock=self.clock, recovery_window=recovery_window
        )
        self.parameters = {
            "client_id": self.client,
            "redirect_uri": self.callback,
            "response_type": "code",
            "scope": "openid",
            "state": "original-state",
            "nonce": "original-nonce",
            "code_challenge_method": "S256",
            "code_challenge": "original-pkce",
        }
        self.request = ValidatedAuthorizationRequest.from_parameters(
            self.issuer, self.parameters, tenant_id=self.tenant_id
        )
        self.active_registration = self.callback

    def start(self):
        return self.runtime.begin(
            self.request,
            browser_transaction_id=self.browser,
            requirements=ContinuationRequirements(
                subject="account-1",
                required_methods=frozenset({"email_verified", "otp"}),
                not_before=self.clock.now,
            ),
            ttl=timedelta(minutes=5),
        )

    def resume(self, flow_id, *, evidence=None, **override):
        arguments = {
            "issuer": self.issuer,
            "client_id": self.client,
            "tenant_id": self.tenant_id,
            "browser_transaction_id": self.browser,
            "registration_is_current": (
                lambda request: request.redirect_uri == self.active_registration
            ),
            "evidence": evidence,
        }
        return self.runtime.resume(flow_id, **(arguments | override))

    def evidence(self, *methods, subject="account-1"):
        return AuthenticationEvidence(subject, self.clock.now, frozenset(methods))
