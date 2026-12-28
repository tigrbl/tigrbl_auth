"""Token coder and refresh-token records for lifecycle tests."""

from __future__ import annotations

from dataclasses import dataclass


from tba_primitives_identity.digests import token_hash


@dataclass
class _Coder:
    issued: int = 0

    async def async_sign_pair(self, **kwargs):
        self.issued += 1
        return f"access-{self.issued}", f"refresh-{self.issued}"

    async def async_decode(self, token: str, **kwargs):
        if token == "presented-refresh":
            return {
                "typ": "refresh",
                "sub": "subject-1",
                "tid": "tenant-1",
                "iss": "https://issuer.example",
                "aud": ["https://resource-a.example", "https://resource-b.example"],
                "scope": "openid profile",
                "cnf": {"jkt": "key-1"},
            }
        kind = "refresh" if token.startswith("refresh-") else "access"
        return {
            "typ": kind,
            "sub": "subject-1",
            "tid": "tenant-1",
            "iss": "https://issuer.example",
            "aud": "https://resource-a.example",
            "scope": "openid profile",
        }


def _refresh_record(**changes):
    record = {
        "token_hash": token_hash("presented-refresh"),
        "token_kind": "refresh",
        "token_profile": "oauth-refresh-token",
        "client_id": "client-1",
        "tenant_id": "tenant-1",
        "subject": "subject-1",
        "active": True,
        "revoked_at": None,
        "used_at": None,
        "refresh_successor_hash": None,
        "refresh_family_id": "family-1",
        "claims": {
            "typ": "refresh",
            "sub": "subject-1",
            "tid": "tenant-1",
            "iss": "https://issuer.example",
            "aud": ["https://resource-a.example", "https://resource-b.example"],
            "scope": "openid profile",
        },
    }
    record.update(changes)
    return record
