from __future__ import annotations

import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from tba_primitives_identity.digests import sha256_text_digest
from tba_runtime_identity.deployment import deployment_from_request
from tba_runtime_identity.engine_resolver import (
    resolve_default_provider,
)
from tba_runtime_identity.settings import settings
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher
from tba_server_identity.security.handler_records import (
    create_handler_record,
    first_handler_record,
    read_handler_record,
    resolve_browser_session_record,
    update_handler_record,
)
from tba_storage_core.tables import Realm, Tenant, User

DEFAULT_BOOTSTRAP_SUPERUSER_ID = "FFFFFFFF-0000-0000-0000-000000000001"
# Used solely to reject the compromised legacy default during upgrades.
_RETIRED_PASSWORD = "AdminPass123!"


def user_is_admin(user: User | None) -> bool:
    if user is None:
        return False
    return bool(
        getattr(user, "is_admin", False) or getattr(user, "is_superuser", False)
    )


def _resolve_provider():
    provider = resolve_default_provider()
    if provider is None:
        raise RuntimeError("identity storage provider has not been configured")
    return provider


@asynccontextmanager
async def _session():
    provider = _resolve_provider()
    _, maker = provider.ensure()
    async with maker() as session:
        try:
            yield session
            commit = getattr(session, "commit", None)
            if callable(commit):
                result = commit()
                if hasattr(result, "__await__"):
                    await result
        except Exception:
            rollback = getattr(session, "rollback", None)
            if callable(rollback):
                result = rollback()
                if hasattr(result, "__await__"):
                    await result
            raise


async def _ensure_default_realm(db: Any) -> Realm:
    default_realm = dict(Realm.DEFAULT_ROWS[0])
    row = await first_handler_record(Realm, db, {"slug": default_realm["slug"]})
    if row is not None:
        return row
    return await create_handler_record(Realm, db, default_realm)


async def _ensure_default_tenant(db: Any, *, tenant_slug: str) -> Tenant:
    default_tenant = dict(Tenant.DEFAULT_ROWS[0])
    default_tenant["slug"] = tenant_slug
    realm = await _ensure_default_realm(db)
    default_tenant.setdefault("realm_id", realm.id)
    row = await first_handler_record(Tenant, db, {"slug": tenant_slug})
    if row is not None:
        return row
    return await create_handler_record(Tenant, db, default_tenant)


async def ensure_default_superuser_async(
    settings_obj: object,
) -> dict[str, str | bool] | None:
    username = str(getattr(settings_obj, "bootstrap_admin_username", "admin")).strip()
    email = str(
        getattr(settings_obj, "bootstrap_admin_email", "admin@example.com")
    ).strip()
    tenant_slug = str(
        getattr(settings_obj, "bootstrap_admin_tenant_slug", "public")
    ).strip()
    password = getattr(settings_obj, "bootstrap_admin_password", None)
    password_text = str(password) if password is not None else ""

    async with _session() as db:
        tenant = await _ensure_default_tenant(db, tenant_slug=tenant_slug)
        existing = await first_handler_record(User, db, {"username": username})
        if existing is None:
            existing = await first_handler_record(User, db, {"email": email})
        if existing is not None:
            if not user_is_admin(existing) or not bool(
                getattr(existing, "is_superuser", False)
            ):
                raise RuntimeError(
                    "bootstrap administrator username or email belongs to an "
                    "existing non-superuser identity"
                )
            if BcryptSecretHasher().verify_secret(
                _RETIRED_PASSWORD, existing.password_hash
            ).verified:
                raise RuntimeError(
                    "Rotate the legacy bootstrap administrator password before startup"
                )
            return None

        if not password_text.strip():
            raise RuntimeError(
                "TBA_AUTH_BOOTSTRAP_ADMIN_PASSWORD must be set when creating "
                "the bootstrap superuser"
            )
        if password_text == _RETIRED_PASSWORD:
            raise RuntimeError("The legacy bootstrap administrator password is retired")
        if len(password_text) < 8 or len(password_text.encode("utf-8")) > 72:
            raise RuntimeError(
                "TBA_AUTH_BOOTSTRAP_ADMIN_PASSWORD requires at least 8 characters "
                "and at most 72 UTF-8 bytes"
            )

        await create_handler_record(
            User,
            db,
            {
                "id": UUID(DEFAULT_BOOTSTRAP_SUPERUSER_ID),
                "tenant_id": tenant.id,
                "username": username,
                "email": email,
                "password_hash": BcryptSecretHasher()
                .hash_secret(password_text)
                .encoded,
                "is_admin": True,
                "is_superuser": True,
                "must_change_password": bool(
                    getattr(settings_obj, "bootstrap_admin_force_password_change", True)
                ),
                "is_active": True,
            },
        )
        return {
            "username": username,
            "email": email,
            "generated_password": False,
        }


async def resolve_admin_user_from_request(
    request,
    *,
    db: Any | None = None,
    allow_password_change_required: bool = False,
) -> User | None:
    if db is None:
        async with _session() as session:
            return await resolve_admin_user_from_request(
                request,
                db=session,
                allow_password_change_required=allow_password_change_required,
            )
    session_row = await resolve_browser_session_record(
        db,
        request,
        deployment=deployment_from_request(request, settings),
    )
    if session_row is None:
        return None
    user = await read_handler_record(User, db, session_row.user_id)
    if user is not None and not bool(getattr(user, "is_active", True)):
        user = None
    if not user_is_admin(user):
        return None
    if bool(getattr(user, "must_change_password", False)) and not allow_password_change_required:
        return None
    return user


async def issue_password_reset_token(
    *, user: User, minutes_valid: int = 15, db: Any | None = None
) -> str:
    if db is None:
        async with _session() as session:
            return await issue_password_reset_token(
                user=user, minutes_valid=minutes_valid, db=session
            )
    token = secrets.token_urlsafe(32)
    row = await read_handler_record(User, db, user.id)
    if row is None:
        raise ValueError("user not found")
    await update_handler_record(
        User,
        db,
        row.id,
        {
            "password_reset_token_hash": sha256_text_digest(token),
            "password_reset_expires_at": datetime.now(timezone.utc)
            + timedelta(minutes=minutes_valid),
        },
    )
    return token


async def consume_password_reset_token(
    *, token: str, new_password: str, db: Any | None = None
) -> User | None:
    if db is None:
        async with _session() as session:
            return await consume_password_reset_token(
                token=token, new_password=new_password, db=session
            )
    digest = sha256_text_digest(token)
    row = await first_handler_record(User, db, {"password_reset_token_hash": digest})
    if row is None:
        return None
    expiry = getattr(row, "password_reset_expires_at", None)
    if expiry is None:
        return None
    effective_expiry = (
        expiry if expiry.tzinfo is not None else expiry.replace(tzinfo=timezone.utc)
    )
    if effective_expiry <= datetime.now(timezone.utc):
        return None
    return await update_handler_record(
        User,
        db,
        row.id,
        {
            "password_hash": BcryptSecretHasher().hash_secret(new_password).encoded,
            "password_reset_token_hash": None,
            "password_reset_expires_at": None,
            "must_change_password": False,
        },
    )


__all__ = [
    "DEFAULT_BOOTSTRAP_SUPERUSER_ID",
    "consume_password_reset_token",
    "ensure_default_superuser_async",
    "issue_password_reset_token",
    "resolve_admin_user_from_request",
    "user_is_admin",
]
