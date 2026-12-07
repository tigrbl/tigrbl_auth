# Scoped identity packages

TBA provides explicit workspace, directory, directory membership, platform administrator and agent identity types. The identity authority applies the storage composition and mounts the routers with an authenticated actor resolver and a scoped grant authorizer. Downstream products use the authority's sign-in flow and evaluate their own product grants.

| Identity | Canonical scope and key |
| --- | --- |
| Workspace | Existing TBA tenant ID, exposed as `workspace_id` |
| Directory | Stable directory ID, owned by one workspace |
| Directory membership | Stable membership ID and a unique directory and principal pair |
| Platform administrator | Unique platform-instance and human principal pair |
| Agent | Agent ID, its own principal, and one owning workspace |

## Compose the application

Provide an `async_sessionmaker` to each repository. Keep that factory bound to the authority's database. Mount each `build_*_router` result using `app.include_router`. Resolvers must derive the actor from validated credentials. Authorizers receive the actor ID, operation permission and its scope. Only affirmative decisions allow operations.

Install the TBA storage composition before enabling these routers. The tenancy migration backfills existing workspace rows as active. Administrator enrollments require explicit provisioning using the platform instance and principal IDs.

## Gate OAuth authorization by directory

Provision separate operator and customer directories in a workspace. Bind each client to its intended directory, then configure `DirectorySignInPolicy` with the restricted client IDs and the authority's verified local-user-to-principal resolver. Set the policy on `app.state.tba_directory_sign_in_policy` for the OAuth authorization runtime. Clients that require directory membership should use the browser authorization-code flow. Configure their allowed grants accordingly.

The restricted-client set is independent of bindings, so unbinding a client's final directory denies that client. At authorization, an active member must belong to an active directory bound to the active client in the same active workspace. Product roles and permissions are granted separately. Previously issued tokens remain governed by the issuer's token revocation and introspection policy.

## Agent execution

Registering an agent creates its principal and its registration in one transaction. Bind only workloads that belong to that workspace. An agent-capable runtime must authenticate the workload, resolve its live binding and evaluate agent grants before an action. Acting on behalf of another principal also requires a TBA delegation grant. Record the acting agent and represented principal separately.

## Verification

The scoped identity integration test mounts all four administration routers, uses durable SQLite records, and checks directory eligibility before and after revocation.
