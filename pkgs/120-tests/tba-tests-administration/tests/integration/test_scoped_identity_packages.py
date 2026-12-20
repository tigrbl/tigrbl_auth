"""Test the mounted identity routes against durable directory records."""

import asyncio
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from tigrbl import TigrblApp

from tba_capability_principal_directory import PrincipalDirectoryCapability
from tba_capability_principal_directory.sign_in import DirectorySignInPolicy
from tba_capability_agent_identity import AgentIdentityCapability
from tba_capability_platform_administrator import PlatformAdministratorCapability
from tba_capability_workspace_administration import WorkspaceAdministrationCapability
from tba_contracts_identity.admin_tenants import AdminTenantCreate
from tba_durability_agent_identity import bind_operations_for_session as bind_agent_identity
from tba_durability_platform_administrator import bind_operations_for_session as bind_platform_administrator
from tba_durability_principal_directory import bind_operations_for_session as bind_principal_directory
from tba_durability_identity.tenants import bind_tenants
from tba_router_principal_directory import build_principal_directory_router
from tba_router_agent_identity import build_agent_identity_router
from tba_router_platform_administrator import build_platform_administrator_router
from tba_router_workspace_administration import build_workspace_administration_router
from tba_storage_agent_identity import TABLE_MODELS as AGENT_TABLES
from tba_storage_oauth.tables import Client
from tba_storage_platform_administrator import TABLE_MODELS as ADMIN_TABLES
from tba_storage_principal_directory import TABLE_MODELS as DIRECTORY_TABLES
from tba_storage_principals.tables import Principal
from tba_storage_tenancy.tables import Realm, Tenant
from tba_storage_workload_identity.tables import WorkloadIdentity


async def _schema(engine):
    models = (Realm, Tenant, Client, Principal, WorkloadIdentity, *ADMIN_TABLES, *DIRECTORY_TABLES, *AGENT_TABLES)
    async with engine.begin() as connection:
        for model in models:
            await connection.run_sync(model.__table__.create)


async def _exercise():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        execution_options={"schema_translate_map": {"authn": None}},
    )
    try:
        await _schema(engine)
        sessions = async_sessionmaker(engine)
        workspaces = bind_tenants(sessions)
        workspace = await workspaces.create_tenant(
            AdminTenantCreate(None, "chopml", "ChopML", "ops@example.test")
        )
        other = await workspaces.create_tenant(
            AdminTenantCreate(None, "other", "Other", "ops@other.test")
        )

        workspace_id = UUID(workspace.tenant_id)
        principal_id = uuid4()
        operator_client, customer_client = uuid4(), uuid4()
        workload_id, foreign_workload_id = uuid4(), uuid4()
        async with sessions.begin() as db:
            await db.execute(Principal.__table__.insert().values(
                id=principal_id, principal_kind="user", subject="person-a",
                tenant_id=str(workspace_id), status="active",
            ))
            for client_id in (operator_client, customer_client):
                await db.execute(Client.__table__.insert().values(
                    id=client_id, client_secret_hash=b"test", redirect_uris="https://example.test/callback",
                    tenant_id=workspace_id, is_active=True,
                ))

            for key, owner in ((workload_id, workspace_id), (foreign_workload_id, other.tenant_id)):
                await db.execute(WorkloadIdentity.__table__.insert().values(
                    id=key, principal_id=str(uuid4()), workload_subject=f"urn:test:workload:{key}",
                    tenant_id=str(owner), status="active",
                ))

        async def authorize(actor_id, _permission, scope):
            return actor_id == "operator" and scope.id in {str(workspace_id), "chopml"}

        async def authenticate(request):
            return request.headers.get("x-test-actor")

        directories = bind_principal_directory(sessions)
        agents = bind_agent_identity(sessions)

        async def resolve_principal(scope, user):
            assert scope == workspace_id
            return principal_id if user == principal_id else None

        policy = DirectorySignInPolicy(
            directories, resolve_principal, restricted_clients=(operator_client, customer_client)
        )
        app = TigrblApp()
        app.include_router(build_principal_directory_router(
            PrincipalDirectoryCapability(directories, authorize), authenticate
        ))
        app.include_router(build_agent_identity_router(
            AgentIdentityCapability(agents, authorize), authenticate
        ))
        app.include_router(build_platform_administrator_router(
            PlatformAdministratorCapability(bind_platform_administrator(sessions), authorize), authenticate
        ))
        app.include_router(build_workspace_administration_router(
            WorkspaceAdministrationCapability(workspaces, authorize, "chopml"), authenticate
        ))
        url = f"/workspaces/{workspace_id}/directories"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get(url)).status_code == 401
            client.headers["x-test-actor"] = "operator"
            assert (await client.get(f"/workspaces/{other.tenant_id}/directories")).status_code == 403
            assert (await client.get(f"/workspaces/{workspace_id}")).json()["workspace_id"] == str(workspace_id)

            created = {}
            for name, client_id in (("Operators", operator_client), ("Customers", customer_client)):
                response = await client.post(url, json={"name": name})
                assert response.status_code == 200, response.text
                directory = f"{url}/{response.json()['id']}"
                response = await client.put(f"{directory}/clients/{client_id}")
                assert response.is_success, response.text
                response = await client.post(f"{directory}/memberships", json={"principal_id": str(principal_id)})
                assert response.is_success, response.text
                created[name] = f"{directory}/memberships/{response.json()['id']}"
                duplicate = await client.post(f"{directory}/memberships", json={"principal_id": str(principal_id)})
                assert duplicate.status_code == 409, duplicate.text

            assert await directories.is_client_eligible(workspace_id, operator_client, principal_id)
            assert await directories.is_client_eligible(workspace_id, customer_client, principal_id)
            assert await policy.allows(operator_client, workspace_id, principal_id)
            assert not await policy.allows(operator_client, workspace_id, uuid4())
            response = await client.post(f"{created['Operators']}/revoke")
            assert response.is_success, response.text
            assert (await client.post(f"{created['Operators']}/reinstate")).status_code == 409
            assert not await policy.allows(operator_client, workspace_id, principal_id)
            assert await directories.is_client_eligible(workspace_id, customer_client, principal_id)

            response = await client.post("/platforms/chopml/administrators", json={"principal_id": str(principal_id)})
            assert response.is_success, response.text
            assert response.json()["platform_instance_id"] == "chopml"
            admin = response.json()["id"]
            for transition in ("suspend", "revoke"):
                denied = await client.post(f"/platforms/chopml/administrators/{admin}/{transition}")
                assert denied.status_code == 409

            response = await client.post(f"/workspaces/{workspace_id}/agents", json={"name": "Report bot"})
            assert response.is_success, response.text
            agent = response.json()
            assert agent["principal_id"] != str(principal_id)
            agent_url = f"/workspaces/{workspace_id}/agents/{agent['id']}"
            assert (await client.put(f"{agent_url}/workloads/{foreign_workload_id}")).status_code == 409
            assert (await client.put(f"{agent_url}/workloads/{workload_id}")).is_success
            assert await agents.resolve_workload_agent(workspace_id, UUID(agent["id"]), workload_id)
            response = await client.post(f"{agent_url}/suspend")
            assert response.json()["status"] == "suspended"
            assert not await agents.resolve_workload_agent(workspace_id, UUID(agent["id"]), workload_id)

            response = await client.post(f"/workspaces/{workspace_id}/retire")
            assert response.json()["is_active"] is False
            assert not await directories.is_client_eligible(workspace_id, customer_client, principal_id)
    finally:
        await engine.dispose()


def test_scoped_identity_routes_and_durable_isolation():
    asyncio.run(asyncio.wait_for(_exercise(), timeout=20))
