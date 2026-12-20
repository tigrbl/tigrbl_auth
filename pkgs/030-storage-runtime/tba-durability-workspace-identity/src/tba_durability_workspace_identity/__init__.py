"""Compatibility names for canonical tenant operations."""

from types import SimpleNamespace

from tba_durability_identity.tenants import bind_tenants


def bind_operations_for_session(session):
    tenants = bind_tenants(session)
    return SimpleNamespace(
        **vars(tenants),
        list_workspaces=tenants.list_tenants,
        read_workspace=tenants.read_tenant,
        create_workspace=tenants.create_tenant,
        update_workspace=tenants.update_tenant,
        retire_workspace=tenants.retire_tenant,
    )


async def import_workspace(connection, workspace_id, spec):
    return await bind_tenants(connection).import_tenant(workspace_id, spec)
