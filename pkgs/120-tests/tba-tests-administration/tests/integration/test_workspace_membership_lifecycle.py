import asyncio

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from tba_capability_workspace_administration import WorkspaceAdministrationCapability
from tba_contracts_identity.principals import TenantMembershipStatus
from tba_durability_authorization_policy.operations import authorization
from tba_durability_identity.memberships import (
    bind_memberships,
    table,
)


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
            operations = bind_memberships(db)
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
            operations = bind_memberships(db)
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
    from tba_capability_policy_administration import PolicyAdministrationCapability
    from tba_concrete_authorization_policy_evaluators_default.tenant import (
        effective_actions,
    )
    from tba_durability_authorization_policy import rbac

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
            members = bind_memberships(db)
            await members.grant_membership("east", "peer")
            policy = rbac.bind_policy(db, "east")
            other = rbac.bind_policy(db, "west")
            cap = PolicyAdministrationCapability(
                lambda: None, create_role=policy.create_role
            )
            role = await cap.callables()["create_role"]("editor")
            assert "grant_role" not in cap.callables()
            await policy.grant_permission(role, "edit")
            grant = await policy.grant_role(role, "peer")
            assert effective_actions(await policy.permission_facts("peer")) == {"edit"}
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
                effective_actions(await policy.permission_facts("peer"))
            await members.reinstate_membership("east", "peer")
        with pytest.raises(RuntimeError):
            async with engine.begin() as db:
                await rbac.bind_policy(db, "east").revoke_role(grant)
                raise RuntimeError("audit write failed")
        async with engine.begin() as db:
            policy = rbac.bind_policy(db, "east")
            assert effective_actions(await policy.permission_facts("peer")) == {"edit"}
            await policy.revoke_role(grant)
            assert not effective_actions(await policy.permission_facts("peer"))
        await engine.dispose()

    asyncio.run(run())


def test_personal_agent_ownership():
    from tba_durability_agent_identity.personal import (
        bind_personal_agents,
    )
    from tba_durability_agent_identity.personal import (
        table as principals,
    )

    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite://",
            execution_options={"schema_translate_map": {"authn": None}},
        )
        async with engine.begin() as db:
            await db.run_sync(principals.create)
            owner = bind_personal_agents(db, "owner")
            other = bind_personal_agents(db, "other")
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


def test_reconcile_tenant_once_preserving_denies_and_revocation():
    from sqlalchemy import select, update
    from tba_concrete_authorization_policy_evaluators_default.tenant import (
        effective_actions,
    )
    from tba_durability_authorization_policy import rbac

    async def run():
        engine = create_async_engine(
            "sqlite+aiosqlite://",
            execution_options={"schema_translate_map": {"authn": None}},
        )
        async with engine.begin() as db:
            for model in (table, rbac.roles, rbac.grants, rbac.permissions):
                await db.run_sync(model.create)
            await db.execute(
                rbac.roles.insert().values(
                    tenant_id="east",
                    name="legacy",
                    permissions=["read", "edit"],
                    denied_permissions=["edit"],
                )
            )
            for tenant in ("east", "west"):
                await db.execute(
                    table.insert().values(
                        tenant_id=tenant, principal_id="member", roles=["legacy"]
                    )
                )
            policy = rbac.bind_policy(db, "east")
            from tba_runtime_authorization_policy.tenant import tenant_policy_evaluation

            cap = tenant_policy_evaluation(db, "east", evaluate=lambda request: None)
            assert await policy.reconcile_legacy_roles() == (3, 1)
            assert await cap.callables()["effective_actions"]("member") == {"read"}
            assert await policy.reconcile_legacy_roles() == (0, 0)
            assert effective_actions(await policy.permission_facts("member")) == {
                "read"
            }
            assert await db.scalar(
                select(table.c.roles).where(table.c.tenant_id == "west")
            ) == ["legacy"]
            grant = await db.scalar(select(rbac.grants.c.id))
            await policy.revoke_role(grant.hex)
            await db.execute(
                update(table)
                .where(table.c.tenant_id == "east")
                .values(roles=["legacy"])
            )
            assert await policy.reconcile_legacy_roles() == (0, 0)
            assert not await policy.permission_facts("member")
            with pytest.raises(TypeError):
                await policy.permission_facts("member", tenant_id="west")
        await engine.dispose()

    asyncio.run(run())


def test_membership_ownership_and_runtime_registration():
    from tba_runtime_identity_storage.tables import DURABLE_RUNTIME_TABLE_SPECS
    from tba_storage_authorization_policy.tables import TABLE_MODELS as policy_models
    from tba_storage_core.tables import TenantMembership
    from tba_storage_principals.tables import TABLE_MODELS

    assert TenantMembership in TABLE_MODELS and TenantMembership not in policy_models
    assert TenantMembership.__table__.fullname == "authn.tenant_memberships"
    (spec,) = [
        spec for spec in DURABLE_RUNTIME_TABLE_SPECS if spec.model is TenantMembership
    ]
    from tba_runtime_identity_storage.inventory import RUNTIME_OPERATION_BY_ALIAS

    ops = {op.alias: op for op in spec.ops}
    assert (
        RUNTIME_OPERATION_BY_ALIAS["TenantMembership", "suspend_membership"]
        is ops["suspend_membership"]
    )
    for name in (
        "suspend_membership",
        "reinstate_membership",
        "revoke_membership",
        "grant_membership",
    ):
        assert callable(ops[name].handler)
        assert ops[name].tx_scope == "read_write"
        assert not ops[name].expose_routes and not ops[name].expose_rpc


def test_identity_admin_binds_only_available_membership_operations():
    from types import SimpleNamespace

    from tba_capability_identity_administration import IdentityAdministrationCapability

    async def allowed(actor, action, scope):
        return actor == "operator" and scope.id == "east"

    async def listing(tenant):
        return (tenant,)

    delegates = dict.fromkeys(
        ("creator", "reader", "updater", "deleter", "lister"), listing
    )
    cap = IdentityAdministrationCapability(
        **delegates,
        memberships=SimpleNamespace(list_memberships=listing),
        authorize=allowed,
    )
    assert "grant_membership" not in cap.callables()
    assert "list_memberships" in cap.capability_report()["delegated_operations"]
    assert asyncio.run(cap.callables()["list_memberships"]("operator", "east")) == (
        "east",
    )
    with pytest.raises(PermissionError):
        asyncio.run(cap.list_memberships("operator", "west"))
