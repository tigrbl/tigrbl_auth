"""Durable authorization membership and delegated-scope operations."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from tba_storage_authorization_policy.tables import (
    AttributePolicy,
    DelegatedAdminScope,
    PolicyCondition,
    Role,
    RoleGrant,
    RolePermission,
)
from tba_storage_principals.tables import TenantMembership
from tigrbl import (
    clear_table_records,
    create_table_record,
    database_from_context,
    field_value,
    first_table_record,
    list_table_records,
    payload_from_context,
    record_identifier,
    update_table_record,
)


def _strings(values: Any) -> tuple[str, ...]:
    if values is None or values == "" or values is False:
        return ()
    if isinstance(values, str):
        return (values,)
    return tuple(sorted({str(value) for value in values if value not in {None, ""}}))


def _scope(values):
    if not values.get("tenant_id") or not values.get("principal_id"):
        raise ValueError("tenant and principal required")
    return {k: str(values[k]) for k in ("tenant_id", "principal_id")}


def _role_id(row):
    from uuid import UUID

    value = str(record_identifier(row))
    try:
        return UUID(value).hex
    except ValueError:
        return value


async def grant_membership(ctx: Mapping[str, Any]) -> object:
    values = payload_from_context(ctx)
    db = database_from_context(ctx)
    scope = _scope(values)
    if values.get("roles") or values.get("status", "active") != "active":
        raise ValueError("use role assignment or membership lifecycle operations")
    existing = await first_table_record(TenantMembership, db, scope)
    if existing is not None:
        if field_value(existing, "status", None) != "active":
            raise PermissionError("membership lifecycle operation required")
        return existing
    return await create_table_record(
        TenantMembership, db, {**scope, "status": "active"}
    )


async def assign_role(ctx: Mapping[str, Any]) -> object:
    values = payload_from_context(ctx)
    db = database_from_context(ctx)
    scope = _scope(values)
    existing = await first_table_record(TenantMembership, db, scope)
    if existing is None or field_value(existing, "status", None) != "active":
        raise PermissionError("active membership required")
    roles = await list_table_records(
        Role, db, {"tenant_id": scope["tenant_id"], "name": values["role_name"]}
    )
    if len(roles) != 1 or field_value(roles[0], "status", None) != "active":
        raise PermissionError("unique active tenant role required")
    grant = {
        **scope,
        "role_id": _role_id(roles[0]),
        "principal_type": "user",
        "resource_type": "tenant",
        "resource_id": scope["tenant_id"],
    }
    for row in await list_table_records(RoleGrant, db, grant):
        if not field_value(row, "revoked_at", None):
            raise PermissionError("duplicate assignment")
    return await create_table_record(RoleGrant, db, grant)


async def role_names_for_principal(ctx: Mapping[str, Any]) -> tuple[str, ...]:
    scope = _scope(payload_from_context(ctx))
    db = database_from_context(ctx)
    membership = await first_table_record(TenantMembership, db, scope)
    if membership is None or field_value(membership, "status", None) != "active":
        return ()
    tenant = scope["tenant_id"]
    grants = await list_table_records(
        RoleGrant,
        db,
        {
            **scope,
            "principal_type": "user",
            "resource_type": "tenant",
            "resource_id": tenant,
        },
    )
    ids = set()
    for row in grants:
        if field_value(row, "revoked_at", None):
            continue
        if any(
            field_value(row, key, None)
            for key in ("conditions", "valid_from", "expires_at")
        ):
            raise PermissionError("conditional grant requires a configured evaluator")
        ids.add(field_value(row, "role_id"))
    roles = await list_table_records(
        Role, db, {"tenant_id": tenant, "status": "active"}
    )
    return tuple(
        sorted({field_value(row, "name") for row in roles if _role_id(row) in ids})
    )


async def _project_role(db, row):
    tenant = field_value(row, "tenant_id", None)
    if tenant is None:
        return row
    facts = await list_table_records(
        RolePermission, db, {"tenant_id": tenant, "role_id": _role_id(row)}
    )
    result = {
        key: field_value(row, key, None)
        for key in ("id", "tenant_id", "name", "status", "inherited_roles")
    }
    for key, effect in (("permissions", "allow"), ("denied_permissions", "deny")):
        result[key] = sorted(
            {
                field_value(f, "action_key")
                for f in facts
                if field_value(f, "effect") == effect
            }
        )
    return result


async def upsert_role(ctx: Mapping[str, Any]) -> object:
    values = dict(payload_from_context(ctx))
    db = database_from_context(ctx)
    filters = {"name": str(values["name"]), "tenant_id": values.get("tenant_id")}
    payload = {
        **filters,
        "inherited_roles": list(_strings(values.get("inherited_roles"))),
        "status": str(values.get("status", "active")),
    }
    tenant = filters["tenant_id"]
    if tenant is None:
        # Global roles have no tenant key and cannot be represented by tenant grants.
        payload.update(
            {
                key: list(_strings(values.get(key)))
                for key in ("permissions", "denied_permissions")
            }
        )
    existing = await first_table_record(Role, db, filters)
    if existing is None:
        row = await create_table_record(Role, db, payload)
    else:
        row = await update_table_record(Role, db, record_identifier(existing), payload)
    if tenant is not None:
        scope = {"tenant_id": tenant, "role_id": _role_id(row)}
        await clear_table_records(RolePermission, db, scope)
        for key, effect in (("permissions", "allow"), ("denied_permissions", "deny")):
            for action in _strings(values.get(key)):
                await create_table_record(
                    RolePermission,
                    db,
                    {**scope, "action_key": action, "effect": effect},
                )
    return await _project_role(db, row)


async def list_roles_for_tenant(ctx: Mapping[str, Any]) -> tuple[object, ...]:
    tenant_id = payload_from_context(ctx).get("tenant_id")
    db = database_from_context(ctx)
    rows = await list_table_records(Role, db)
    return tuple(
        [
            await _project_role(db, row)
            for row in rows
            if field_value(row, "tenant_id") in {None, tenant_id}
        ]
    )


async def upsert_attribute_policy(
    ctx: Mapping[str, Any],
) -> tuple[object, list[object]]:
    values = dict(payload_from_context(ctx))
    db = database_from_context(ctx)
    filters = {
        "name": values["name"],
        "tenant_id": values.get("tenant_id"),
    }
    existing = await first_table_record(AttributePolicy, db, filters)
    payload = {
        "name": values["name"],
        "tenant_id": values.get("tenant_id"),
        "client_id": values.get("client_id"),
        "permission": values["permission"],
        "effect": str(values.get("effect", "allow")),
        "required_attributes": dict(values.get("required_attributes") or {}),
        "status": "active",
    }
    if existing is None:
        row = await create_table_record(AttributePolicy, db, payload)
    else:
        row = await update_table_record(
            AttributePolicy, db, record_identifier(existing), payload
        )
    policy_id = record_identifier(row)
    await clear_table_records(PolicyCondition, db, {"policy_id": policy_id})
    conditions = [
        await create_table_record(
            PolicyCondition,
            db,
            {"policy_id": policy_id, **dict(condition)},
        )
        for condition in values.get("dynamic_conditions", ())
    ]
    return row, conditions


async def list_active_attribute_policies(
    ctx: Mapping[str, Any],
) -> tuple[tuple[object, list[object]], ...]:
    values = dict(payload_from_context(ctx))
    filters: dict[str, Any] = {"status": "active"}
    if values.get("tenant_id") is not None:
        filters["tenant_id"] = values["tenant_id"]
    db = database_from_context(ctx)
    rows = await list_table_records(AttributePolicy, db, filters)
    collected = []
    for row in rows:
        conditions = await list_table_records(
            PolicyCondition, db, {"policy_id": record_identifier(row)}
        )
        collected.append((row, conditions))
    return tuple(collected)


async def grant_delegated_scope(ctx: Mapping[str, Any]) -> object:
    values = dict(payload_from_context(ctx))
    db = database_from_context(ctx)
    subject = str(values.pop("subject"))
    payload = {"subject": subject, "status": "active", **values}
    existing = await first_table_record(DelegatedAdminScope, db, {"subject": subject})
    if existing is None:
        return await create_table_record(DelegatedAdminScope, db, payload)
    return await update_table_record(
        DelegatedAdminScope, db, record_identifier(existing), payload
    )


async def revoke_delegated_scope(ctx: Mapping[str, Any]) -> object:
    subject = str(payload_from_context(ctx).get("subject") or "")
    db = database_from_context(ctx)
    existing = await first_table_record(DelegatedAdminScope, db, {"subject": subject})
    if existing is None:
        raise LookupError(subject)
    return await update_table_record(
        DelegatedAdminScope,
        db,
        record_identifier(existing),
        {"status": "revoked"},
    )


async def delegated_scope_for_subject(ctx: Mapping[str, Any]) -> object | None:
    subject = str(payload_from_context(ctx).get("subject") or "")
    return await first_table_record(
        DelegatedAdminScope,
        database_from_context(ctx),
        {"subject": subject},
    )


async def list_active_delegated_scopes(
    ctx: Mapping[str, Any],
) -> tuple[object, ...]:
    rows = await list_table_records(
        DelegatedAdminScope,
        database_from_context(ctx),
        {"status": "active"},
    )
    return tuple(rows)


__all__ = [
    "assign_role",
    "delegated_scope_for_subject",
    "grant_delegated_scope",
    "grant_membership",
    "list_active_attribute_policies",
    "list_active_delegated_scopes",
    "list_roles_for_tenant",
    "revoke_delegated_scope",
    "role_names_for_principal",
    "upsert_role",
    "upsert_attribute_policy",
]
