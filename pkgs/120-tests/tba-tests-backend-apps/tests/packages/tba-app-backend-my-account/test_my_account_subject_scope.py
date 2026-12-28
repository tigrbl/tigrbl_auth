from __future__ import annotations

from importlib import import_module
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tba_auth.tables import AuthSession, Client, Consent, Tenant, User
from tba_provider_identity_jose.key_management import hash_pw
from tba_provider_secret_hashing_bcrypt import BcryptSecretHasher

account_session_module = import_module("tba_app_backend_my_account.sessions")
account_consent_module = import_module("tba_app_backend_my_account.consents")
account_user_module = import_module("tba_app_backend_my_account.profiles")


async def _tenant(db: AsyncSession, label: str, row_id) -> Tenant:
    suffix = uuid4().hex[:8]
    row = Tenant(
        slug=f"{label}-{suffix}",
        name=f"{label.title()} Tenant",
        email=f"{label}-{suffix}@example.test",
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


async def _user(db: AsyncSession, tenant_id, username: str, row_id) -> User:
    row = User(
        tenant_id=tenant_id,
        username=username,
        email=f"{username}@example.test",
        password_hash=hash_pw("CurrentPass123!"),
        is_active=True,
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


async def _client(db: AsyncSession, tenant_id, row_id) -> Client:
    row = Client(
        tenant_id=tenant_id,
        client_secret_hash=hash_pw("client-secret"),
        redirect_uris="https://client.example/callback",
        grant_types="authorization_code",
        response_types="code",
        is_active=True,
    )
    row.id = row_id
    row._fixture_id = row_id
    db.add(row)
    await db.commit()
    return row


@pytest.mark.asyncio
async def test_my_account_handlers_are_current_subject_scoped(
    db_session: AsyncSession,
) -> None:
    tenant_id = uuid4()
    alice_id = uuid4()
    bob_id = uuid4()
    client_id = uuid4()
    await _tenant(db_session, "my-account", tenant_id)
    await _user(db_session, tenant_id, "alice-account", alice_id)
    await _user(db_session, tenant_id, "bob-account", bob_id)
    await _client(db_session, tenant_id, client_id)
    alice_session_id = uuid4()
    bob_session_id = uuid4()
    alice_consent_id = uuid4()
    bob_consent_id = uuid4()
    alice_session = AuthSession(
        tenant_id=tenant_id,
        user_id=alice_id,
        username="alice-account",
        session_state="active",
    )
    alice_session.id = alice_session_id
    bob_session = AuthSession(
        tenant_id=tenant_id,
        user_id=bob_id,
        username="bob-account",
        session_state="active",
    )
    bob_session.id = bob_session_id
    alice_consent = Consent(
        tenant_id=tenant_id,
        user_id=alice_id,
        client_id=client_id,
        scope="openid profile",
        state="active",
    )
    alice_consent.id = alice_consent_id
    bob_consent = Consent(
        tenant_id=tenant_id,
        user_id=bob_id,
        client_id=client_id,
        scope="openid email",
        state="active",
    )
    bob_consent.id = bob_consent_id
    db_session.add_all([alice_session, bob_session, alice_consent, bob_consent])
    await db_session.commit()
    current_alice = SimpleNamespace(id=alice_id, tenant_id=tenant_id)

    profile = await account_user_module.get_account_profile(
        current_user=current_alice,
        db=db_session,
    )
    sessions = await account_session_module.list_account_sessions(
        current_user=current_alice,
        db=db_session,
    )
    consents = await account_consent_module.list_account_consents(
        current_user=current_alice,
        db=db_session,
    )
    apps = await account_consent_module.list_account_authorized_apps(
        current_user=current_alice,
        db=db_session,
    )

    assert profile.id == str(alice_id)
    assert {item.id for item in sessions} == {str(alice_session_id)}
    assert {item.id for item in consents} == {alice_consent_id}
    assert {item.client_id for item in apps} == {client_id}

    with pytest.raises(Exception) as missing_session:
        await account_session_module.revoke_account_session(
            str(bob_session_id),
            current_user=current_alice,
            db=db_session,
        )
    assert getattr(missing_session.value, "status_code", None) == 404

    with pytest.raises(Exception) as missing_consent:
        await account_consent_module.revoke_account_consent(
            str(bob_consent_id),
            current_user=current_alice,
            db=db_session,
        )
    assert getattr(missing_consent.value, "status_code", None) == 404

    revoked = await account_session_module.revoke_account_session(
        str(alice_session_id),
        current_user=current_alice,
        db=db_session,
    )
    revoked_consent = await account_consent_module.revoke_account_consent(
        str(alice_consent_id),
        current_user=current_alice,
        db=db_session,
    )

    assert revoked.status == "revoked"
    assert revoked_consent.state == "revoked"


@pytest.mark.asyncio
async def test_my_account_password_change_uses_secret_provider(
    db_session: AsyncSession,
) -> None:
    tenant_id = uuid4()
    user_id = uuid4()
    await _tenant(db_session, "password-change", tenant_id)
    await _user(db_session, tenant_id, "password-account", user_id)
    current_user = SimpleNamespace(id=user_id, tenant_id=tenant_id)

    with pytest.raises(Exception) as invalid:
        await account_user_module.change_account_password(
            payload=account_user_module.MyAccountPasswordChangeIn(
                current_password="WrongPass123!",
                new_password="ReplacementPass123!",
            ),
            current_user=current_user,
            db=db_session,
        )
    assert getattr(invalid.value, "status_code", None) == 400

    changed = await account_user_module.change_account_password(
        payload=account_user_module.MyAccountPasswordChangeIn(
            current_password="CurrentPass123!",
            new_password="ReplacementPass123!",
        ),
        current_user=current_user,
        db=db_session,
    )
    db_session.expire_all()
    row = await db_session.get(User, user_id)

    assert changed.status == "changed"
    assert row is not None
    assert BcryptSecretHasher().verify_secret(
        "ReplacementPass123!",
        row.password_hash,
    ).verified
