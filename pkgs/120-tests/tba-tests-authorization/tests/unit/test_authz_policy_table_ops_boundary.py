from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from tba_runtime_identity_storage import (
    assign_role,
    grant_delegated_scope,
    grant_membership,
    list_active_attribute_policies,
    revoke_delegated_scope,
    role_names_for_principal,
    upsert_attribute_policy,
)
from tba_storage_core.tables.delegated_admin_scope import DelegatedAdminScope
from tigrbl import first_table_record, list_table_records

ROOT = Path(__file__).resolve().parents[5]


async def _op(model, operation: str, db, **payload):
    return await getattr(model, operation)({"payload": payload, "db": db})


async def _runtime_op(operation, db, **payload):
    return await operation({"payload": payload, "db": db})


def test_authz_policy_store_facade_is_removed() -> None:
    assert importlib.util.find_spec("tba_storage_core.authz_policy_store") is None
    assert not (
        ROOT
        / "pkgs"
        / "001-storage"
        / "tba-storage-core"
        / "src"
        / "tba_storage_core"
        / "authz_policy_store.py"
    ).exists()


@pytest.mark.asyncio
async def test_rbac_assignment_helpers_are_runtime_owned(administrator_storage) -> None:
    from tba_durability_authorization_policy.operations.authorization import upsert_role

    for tenant, names in (
        ("tenant-a", ("reader", "editor")),
        ("tenant-b", ("other-tenant",)),
    ):
        await _runtime_op(
            grant_membership,
            administrator_storage,
            tenant_id=tenant,
            principal_id="alice",
        )
        for name in names:
            await _runtime_op(
                upsert_role,
                administrator_storage,
                tenant_id=tenant,
                name=name,
                permissions=("read",),
            )
            await _runtime_op(
                assign_role,
                administrator_storage,
                tenant_id=tenant,
                principal_id="alice",
                role_name=name,
            )
    with pytest.raises(ValueError):
        await _runtime_op(
            grant_membership,
            administrator_storage,
            tenant_id="tenant-a",
            principal_id="bob",
            roles=("revoked",),
            status="revoked",
        )
    with pytest.raises(PermissionError):
        await _runtime_op(
            assign_role,
            administrator_storage,
            tenant_id="tenant-a",
            principal_id="alice",
            role_name="other-tenant",
        )

    assert await _runtime_op(
        role_names_for_principal,
        administrator_storage,
        principal_id="alice",
        tenant_id="tenant-a",
    ) == ("editor", "reader")
    assert await _runtime_op(
        role_names_for_principal,
        administrator_storage,
        principal_id="alice",
        tenant_id="tenant-b",
    ) == ("other-tenant",)
    with pytest.raises(ValueError, match="tenant and principal required"):
        await _runtime_op(
            role_names_for_principal, administrator_storage, principal_id="alice"
        )
    assert (
        await _runtime_op(
            role_names_for_principal,
            administrator_storage,
            principal_id="bob",
            tenant_id="tenant-a",
        )
        == ()
    )


@pytest.mark.asyncio
async def test_abac_policy_condition_helpers_are_runtime_owned(
    administrator_storage,
) -> None:
    row, conditions = await _runtime_op(
        upsert_attribute_policy,
        administrator_storage,
        name="tenant-risk",
        tenant_id="tenant-a",
        permission="client.update",
        required_attributes={"tenant_id": "tenant-a"},
        dynamic_conditions=({"field_name": "risk", "operator": "lte", "expected": 2},),
    )
    assert row["name"] == "tenant-risk"
    assert [condition["field_name"] for condition in conditions] == ["risk"]

    row, conditions = await _runtime_op(
        upsert_attribute_policy,
        administrator_storage,
        name="tenant-risk",
        tenant_id="tenant-a",
        permission="client.update",
        required_attributes={"tenant_id": "tenant-a", "mfa": True},
        dynamic_conditions=(
            {"field_name": "device_trust", "operator": "eq", "expected": "managed"},
        ),
    )

    active = await _runtime_op(
        list_active_attribute_policies,
        administrator_storage,
        tenant_id="tenant-a",
    )

    assert row["required_attributes"] == {"tenant_id": "tenant-a", "mfa": True}
    assert len(active) == 1
    active_row, active_conditions = active[0]
    assert active_row["name"] == "tenant-risk"
    assert [condition["field_name"] for condition in active_conditions] == [
        "device_trust"
    ]


@pytest.mark.asyncio
async def test_delegated_admin_scope_ops_are_runtime_owned(
    administrator_storage,
) -> None:
    granted = await _runtime_op(
        grant_delegated_scope,
        administrator_storage,
        subject="delegate",
        tenant_ids=["tenant-a"],
        permissions=["client.read"],
        visible_client_fields=["id", "name"],
        mutable_client_fields=["name"],
    )
    looked_up = await first_table_record(
        DelegatedAdminScope, administrator_storage, {"subject": "delegate"}
    )

    assert looked_up == granted
    assert [
        row["subject"]
        for row in await list_table_records(
            DelegatedAdminScope, administrator_storage, {"status": "active"}
        )
    ] == ["delegate"]

    revoked = await _runtime_op(
        revoke_delegated_scope, administrator_storage, subject="delegate"
    )

    assert revoked["status"] == "revoked"
    assert (
        await list_table_records(
            DelegatedAdminScope, administrator_storage, {"status": "active"}
        )
        == []
    )
