"""Transactional encrypted OIDC state for workers sharing a local SQLite file."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager


class SQLiteState:
    """Supply an AESGCM instance keyed separately from the database."""

    def __init__(self, path, cipher):
        if not path or str(path) == ":memory:":
            raise ValueError("Expected a persistent database path")
        self.path = path
        self.cipher = cipher
        with closing(sqlite3.connect(path)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS oidc_state (namespace TEXT PRIMARY KEY, value BLOB NOT NULL)"
            )

    @contextmanager
    def edit(self, namespace):
        aad = namespace.encode("utf-8")
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT value FROM oidc_state WHERE namespace=?", (namespace,)
            ).fetchone()
            state = {}
            if row:
                blob = row[0]
                state = json.loads(self.cipher.decrypt(blob[:12], blob[12:], aad))
            yield state
            data = json.dumps(state, separators=(",", ":"), allow_nan=False).encode()
            nonce = os.urandom(12)
            value = nonce + self.cipher.encrypt(nonce, data, aad)
            db.execute(
                "INSERT OR REPLACE INTO oidc_state VALUES (?, ?)", (namespace, value)
            )
