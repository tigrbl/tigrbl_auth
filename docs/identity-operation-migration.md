# Migrating scoped identity operations

## Package ownership

The principals component owns TenantMembership. The schema, physical table
authn.tenant_memberships, primary keys and unique tenant/principal key stay in
place. Upgrade the principals, authorization-policy and storage-core components
together. Existing storage-core imports still resolve to the same class.
Replace direct imports from tba_storage_authorization_policy.tables with
tba_storage_principals.tables. Do not drop or recreate the membership table.

The tenant lifecycle lives in tba_durability_identity.tenants. The workspace
packages project tenant records and retain the workspace routes and permission
names. Platform administrator enrollment remains a separate platform-scoped
assignment. Operator resource and key administration do not implement this
enrollment lifecycle. Directory enrollment cannot grant tenant membership.

## Caller-owned transactions

Bind the session used for the surrounding unit of work. Passing a session
factory instead creates a transaction for each call. Use a shared session
when a mutation and an audit write must roll back together.

~~~python
from tba_durability_identity.memberships import bind_memberships
from tba_durability_identity.tenants import bind_tenants
from tba_durability_authorization_policy.rbac import bind_policy
from tba_durability_agent_identity.personal import bind_personal_agents

async with sessions.begin() as session:
    tenants = bind_tenants(session)
    memberships = bind_memberships(session)
    policy = bind_policy(session, tenant_id)
    agents = bind_personal_agents(session, owner_id)
~~~

Supply memberships and an authorizer together to IdentityAdministrationCapability.
The workspace adapter accepts tenants, an authorizer and the platform instance
ID. The directory, platform administrator and agent packages each expose
bind_operations_for_session. Inject those bound operations into their capabilities.
Use authorized capabilities at application boundaries. Storage operations alone
do not authenticate actors or enforce caller permissions.

## Tenant authorization cutover

1. Back up the database and stop legacy writers. Ensure role_grants and
   role_permissions exist. Inventory global roles separately. They have no
   tenant key and remain outside tenant reconciliation.
2. Before enabling normalized readers, run the following for each tenant in
   a migration transaction. Check grants and denies against the source data
   before committing. The returned pair counts newly inserted permissions and grants.

~~~python
async with sessions.begin() as session:
    policy = bind_policy(session, tenant_id)
    permissions_added, grants_added = await policy.reconcile_legacy_roles()
    assert await policy.reconcile_legacy_roles() == (0, 0)
~~~

3. Reconciliation clears consumed JSON arrays. It rejects unknown or duplicate
   role names and divergent permission sets. A prior revoked or conditional
   tenant grant prevents the creation of a new unconditional grant. Resolve
   conflicts before retrying. Roll back the transaction on any error.
4. Verify suspended and revoked memberships remain inactive. Grant membership
   explicitly before assigning roles. Use tenant_policy_evaluation from
   tba_runtime_authorization_policy.tenant for the configured decision point
   and unconditional direct actions. Conditional or time-limited grants
   require an evaluator that understands those restrictions.
5. Keep legacy writers disabled. Rolling back after commit requires restoring
   the pre-cutover data and matching package versions together.

The deprecated tba-access source is retained under pkgs/990-deprecated-unpublished.
Its application-specific data is outside the tenant role reconciliation above.
No migration or deployment runs on import.
