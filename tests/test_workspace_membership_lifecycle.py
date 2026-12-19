import asyncio

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from tba_capability_workspace_administration import WorkspaceAdministrationCapability
from tba_contracts_identity.principals import TenantMembershipStatus
from tba_durability_authorization_policy.memberships import (
    TenantMembershipOperations,
    table,
)
from tba_durability_authorization_policy.operations import authorization


def test_membership_lifecycle(tmp_path):
    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite:///" + (tmp_path / "tenant.db").as_posix(),
            execution_options={"schema_translate_map": {"authn": None}},
        )

        async def authorize(actor, action, scope):
            return (
                actor == "manager"
                and scope.id == "east"
                and action.startswith("workspace.members.")
            )

        async with engine.begin() as db:
            await db.run_sync(table.create)
            operations = TenantMembershipOperations(db)
            cap = WorkspaceAdministrationCapability(
                None, authorize, "instance", memberships=operations
            )
            assert "grant_membership" in cap.callables()
            assert (
                "grant_membership"
                not in WorkspaceAdministrationCapability(
                    None, authorize, "instance"
                ).callables()
            )
            await operations.grant_membership("west", "peer")
            await cap.grant_membership("manager", "east", "peer")
            assert len(await cap.list_memberships("manager", "east")) == 1
            for args in (
                ("manager", "west", "peer"),
                ("peer", "east", "manager"),
                ("manager", "east", "manager"),
            ):
                with pytest.raises(PermissionError):
                    await cap.suspend_membership(*args)
            await cap.suspend_membership("manager", "east", "peer")
            assert (
                await operations.read_membership("west", "peer")
            ).status.value == "active"
            assert (
                await cap.read_membership("manager", "east", "peer")
            ).status.value == "suspended"
            await cap.reinstate_membership("manager", "east", "peer")
            await cap.revoke_membership("manager", "east", "peer")
        async with engine.begin() as db:
            operations = TenantMembershipOperations(db)
            assert (
                await operations.read_membership("east", "peer")
            ).status.value == "revoked"
            with pytest.raises(PermissionError):
                await operations.reinstate_membership("east", "peer")
        await engine.dispose()

    asyncio.run(run())


@pytest.mark.parametrize(
    "source,expected",
    [
        ("locked", "suspended"),
        ("disabled", "suspended"),
        ("deleted", "revoked"),
        ("active", "active"),
    ],
)
def test_legacy_status(source, expected):
    assert TenantMembershipStatus(source).value == expected


def test_role_scope_and_status(monkeypatch):
    async def suspended(*args):
        return {"status": "suspended", "roles": []}

    monkeypatch.setattr(authorization, "first_table_record", suspended)
    payload = {"principal_id": "peer", "role_name": "editor"}
    ctx = {"payload": payload, "db": object()}
    with pytest.raises(ValueError):
        asyncio.run(authorization.role_names_for_principal(ctx))
    payload["tenant_id"] = "east"
    with pytest.raises(PermissionError):
        asyncio.run(authorization.assign_role(ctx))


def test_normalized_policy_and_rollback():
    from tba_durability_authorization_policy import rbac
    from tba_capability_policy_administration import PolicyAdministrationCapability

    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite://",
            execution_options={"schema_translate_map": {"authn": None}},
        )
        async with engine.begin() as db:
            for model in (
                table,
                rbac.roles,
                rbac.grants,
                rbac.permissions,
                rbac.groups,
                rbac.members,
            ):
                await db.run_sync(model.create)
            members = TenantMembershipOperations(db)
            await members.grant_membership("east", "peer")
            policy = rbac.TenantPolicyOperations(db, "east")
            other = rbac.TenantPolicyOperations(db, "west")
            cap = PolicyAdministrationCapability(
                lambda: None, create_role=policy.create_role
            )
            role = await cap.callables()["create_role"]("editor")
            assert "grant_role" not in cap.callables()
            await policy.grant_permission(role, "edit")
            grant = await policy.grant_role(role, "peer")
            assert await policy.effective_actions("peer") == {"edit"}
            group = await policy.create_group("team")
            await policy.add_group_member(group, "peer")
            with pytest.raises(PermissionError):
                await policy.add_group_member(group, "peer")
            with pytest.raises(PermissionError):
                await policy.grant_role(role, "peer")
            with pytest.raises(PermissionError):
                await other.update_group(group, "other")
            with pytest.raises(PermissionError):
                await other.revoke_role(grant)
            await policy.remove_group_member(group, "peer")
            await policy.retire_group(group)
            with pytest.raises(PermissionError):
                await policy.add_group_member(group, "peer")
            await members.suspend_membership("east", "peer")
            with pytest.raises(PermissionError):
                await policy.grant_role(role, "peer")
            with pytest.raises(PermissionError):
                await policy.effective_actions("peer")
            await members.reinstate_membership("east", "peer")
        with pytest.raises(RuntimeError):
            async with engine.begin() as db:
                await rbac.TenantPolicyOperations(db, "east").revoke_role(grant)
                raise RuntimeError("audit write failed")
        async with engine.begin() as db:
            policy = rbac.TenantPolicyOperations(db, "east")
            assert await policy.effective_actions("peer") == {"edit"}
            await policy.revoke_role(grant)
            assert not await policy.effective_actions("peer")
        await engine.dispose()

    asyncio.run(run())


def test_personal_agent_ownership():
    from tba_durability_agent_identity.personal import (
        PersonalAgents,
        table as principals,
    )

    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite://",
            execution_options={"schema_translate_map": {"authn": None}},
        )
        async with engine.begin() as db:
            await db.run_sync(principals.create)
            owner = PersonalAgents(db, "owner")
            other = PersonalAgents(db, "other")
            key = await owner.register("Agent")
            assert not await other.list_agents()
            with pytest.raises(PermissionError):
                await other.suspend(key)
            await owner.suspend(key)
            await owner.reinstate(key)
            await owner.revoke(key)
            with pytest.raises(PermissionError):
                await owner.reinstate(key)
            assert (await owner.list_agents())[0].status == "revoked"
        await engine.dispose()

    asyncio.run(run())
