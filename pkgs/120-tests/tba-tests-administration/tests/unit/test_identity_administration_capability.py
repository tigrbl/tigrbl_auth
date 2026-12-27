from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from tba_capability_identity_administration import IdentityAdministrationCapability
from tba_contracts_identity.admin_identities import (
    AdminIdentity,
    AdminIdentityCreate,
    AdminIdentityUpdate,
    IdentityAdministrationPolicyError,
    IdentityAdministrationValidationError,
)
from tba_contracts_identity.admin_tenants import PlatformAdministrator

ROOT = Path(__file__).resolve().parents[5]
IDENTITY_API = (
    ROOT
    / "pkgs/090-backend-apps/tba-app-backend-platform-administration/src/tba_app_backend_platform_administration/identities.py"
)
PLATFORM_ADMIN_PROJECT = (
    ROOT
    / "pkgs/090-backend-apps/tba-app-backend-platform-administration/pyproject.toml"
)


def _identity(
    identity_id: str = "identity-1",
    tenant_id: str = "tenant-1",
    *,
    is_admin: bool = False,
    is_superuser: bool = False,
) -> AdminIdentity:
    return AdminIdentity(
        identity_id,
        tenant_id,
        "user-one",
        "user@example.test",
        is_admin=is_admin,
        is_superuser=is_superuser,
    )


def _capability(
    events: list[str],
    *,
    current: AdminIdentity | None = None,
) -> IdentityAdministrationCapability:
    async def lister(tenant_id: str):
        events.append(f"list:{tenant_id}")
        return (_identity(tenant_id=tenant_id),)

    async def creator(spec: AdminIdentityCreate):
        events.append(f"create:{spec.tenant_id}:{spec.username}")
        return _identity(tenant_id=spec.tenant_id)

    async def reader(identity_id: str):
        events.append(f"read:{identity_id}")
        return current or _identity(identity_id)

    async def updater(identity_id: str, spec: AdminIdentityUpdate):
        events.append(f"update:{identity_id}:{spec.username}")
        return current or _identity(identity_id)

    async def deleter(identity_id: str):
        events.append(f"delete:{identity_id}")
        return current or _identity(identity_id)

    return IdentityAdministrationCapability(
        lister=lister,
        creator=creator,
        reader=reader,
        updater=updater,
        deleter=deleter,
    )


def test_identity_capability_reports_complete_operation_set() -> None:
    report = _capability([]).capability_report()

    assert report["capability_id"] == "identity-admin.identities"
    membership_ops = {
        "list_memberships",
        "read_membership",
        "grant_membership",
        "suspend_membership",
        "reinstate_membership",
        "revoke_membership",
    }
    assert not membership_ops.intersection(_capability([]).callables())
    assert set(report["operations"]) == membership_ops | {
        "create_identity",
        "delete_identity",
        "list_identities",
        "read_identity",
        "update_identity",
    }
    assert (
        set(report["delegated_operations"])
        == set(report["operations"]) - membership_ops
    )


def test_identity_capability_rejects_cross_tenant_non_superuser_access() -> None:
    actor = PlatformAdministrator("actor", "tenant-1", is_admin=True)

    with pytest.raises(IdentityAdministrationPolicyError, match="cross-tenant"):
        asyncio.run(_capability([]).call("list_identities", actor, "tenant-2"))


def test_identity_capability_rejects_privilege_escalation() -> None:
    actor = PlatformAdministrator("actor", "tenant-1", is_admin=True)
    spec = AdminIdentityCreate(
        "tenant-1",
        "new-admin",
        "admin@example.test",
        "password",
        is_admin=True,
    )

    with pytest.raises(IdentityAdministrationPolicyError, match="privileged"):
        asyncio.run(_capability([]).call("create_identity", actor, spec))


@pytest.mark.parametrize("superuser", [True, False])
def test_tenant_admin_cannot_demote_or_delete_privileged_identity(superuser: bool) -> None:
    events: list[str] = []
    actor = PlatformAdministrator("actor", "tenant-1", is_admin=True)
    current = _identity(is_admin=True, is_superuser=superuser)
    service = _capability(events, current=current)
    changes = AdminIdentityUpdate(is_admin=False, is_superuser=False)
    with pytest.raises(IdentityAdministrationPolicyError):
        asyncio.run(service.update_identity(actor, current.identity_id, changes))
    with pytest.raises(IdentityAdministrationPolicyError):
        asyncio.run(service.delete_identity(actor, current.identity_id))
    assert events == ["read:identity-1", "read:identity-1"]


def test_identity_capability_prevents_self_deactivation_and_deletion() -> None:
    current = _identity("actor", "tenant-1", is_admin=True, is_superuser=True)
    actor = PlatformAdministrator("actor", "tenant-1", is_admin=True, is_superuser=True)
    capability = _capability([], current=current)

    with pytest.raises(IdentityAdministrationValidationError, match="deactivate"):
        asyncio.run(
            capability.call(
                "update_identity",
                actor,
                "actor",
                AdminIdentityUpdate(is_active=False),
            )
        )
    with pytest.raises(IdentityAdministrationValidationError, match="delete"):
        asyncio.run(capability.call("delete_identity", actor, "actor"))


def test_identity_api_is_http_only_and_does_not_hash_or_mutate_storage() -> None:
    source = IDENTITY_API.read_text(encoding="utf-8")

    assert "tba_storage_core" not in source
    assert "BcryptSecretHasher" not in source
    assert "create_table_record" not in source
    assert "update_table_record" not in source
    assert "delete_table_record" not in source
    assert "identity_administration_for_request" in source


def test_platform_admin_api_has_no_storage_or_hashing_provider_dependency() -> None:
    project = PLATFORM_ADMIN_PROJECT.read_text(encoding="utf-8")

    assert '"tba-storage-core==' not in project
    assert '"tba-runtime-identity-storage==' not in project
    assert '"tba-runtime-identity-administration==' not in project
    assert '"tba-provider-secret-hashing-bcrypt==' not in project
