"""Authorization scope ceilings and consent filtering."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from tigrbl import field_value
from tba_runtime_identity_storage.ops.consents import list_consents_for_user
from tba_runtime_identity_storage.ops.oauth_state import (
    read_client_registration,
)


from .client_registration_support import DEFAULT_CLIENT_SCOPES


_DEFAULT_CLIENT_SCOPE_SET = frozenset(DEFAULT_CLIENT_SCOPES)


def _scope_set(value: object) -> frozenset[str]:
    if not isinstance(value, str):
        return frozenset()
    return frozenset(value.split())


def _claim_scopes(claims: Mapping[str, object]) -> frozenset[str]:
    required: set[str] = set()
    for target in ("id_token", "userinfo"):
        if target not in claims:
            continue
        target_claims = claims.get(target)
        if not isinstance(target_claims, Mapping):
            raise ValueError(f"{target} claims must be an object")
        if "email" in target_claims:
            required.add("email")
        if any(key in target_claims for key in ("name", "preferred_username")):
            required.add("profile")
    return frozenset(required)


async def _client_scope_ceiling(db: Any, client_id: UUID) -> frozenset[str]:
    aggregate = await read_client_registration(
        {"payload": {"client_id": client_id}, "db": db}
    )
    if aggregate is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    metadata = field_value(aggregate.get("registration"), "registration_metadata")
    if metadata is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    if not isinstance(metadata, Mapping):
        return frozenset()
    registered_scope = metadata.get("scope")
    if registered_scope is None:
        return _DEFAULT_CLIENT_SCOPE_SET
    return _scope_set(registered_scope)


def _consent_is_active(row: object, *, now: datetime) -> bool:
    if field_value(row, "state") != "active":
        return False
    if field_value(row, "revoked_at") is not None:
        return False
    expires_at = field_value(row, "expires_at")
    if expires_at is None:
        return True
    if not isinstance(expires_at, datetime):
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > now


async def _consented_scopes(
    db: Any,
    *,
    user_id: UUID,
    tenant_id: UUID,
    client_id: UUID,
) -> frozenset[str]:
    rows = await list_consents_for_user(
        {
            "payload": {"user_id": user_id, "tenant_id": tenant_id},
            "db": db,
        }
    )
    now = datetime.now(timezone.utc)
    approved: set[str] = set()
    for row in rows:
        if (
            str(field_value(row, "user_id")) != str(user_id)
            or str(field_value(row, "tenant_id")) != str(tenant_id)
            or str(field_value(row, "client_id")) != str(client_id)
            or not _consent_is_active(row, now=now)
        ):
            continue
        approved.update(_scope_set(field_value(row, "scope")))
    return frozenset(approved)
