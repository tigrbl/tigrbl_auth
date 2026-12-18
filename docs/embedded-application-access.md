# Embedded application access audit

Baseline bdf4e3ca1 against Platform Core 71dac4f. The host has separate platform and customer OIDC directories. An account can participate in several workspaces. A directory subject is scoped by platform, issuer and directory. Never join records by email.

| Surface | Existing TBA implementation | Host integration needed |
|---|---|---|
| Operator, customer and account lifecycle | IdentityAdministrationCapability, scoped identity contracts | Resolve verified local membership, enforce status before dispatch and bind invitation redemption to a verified identity |
| Workspace lifecycle | WorkspaceAdministrationCapability and WorkspaceRepository | Connect canonical tenant records to host memberships and account ownership, preserving revision checks |
| My Account | AccountSelfServiceCapability exposes profile, sessions, consents and authorized apps | Bind application sessions and connected apps, preserve upstream credential handoff |
| Members, teams, invitations, roles, grants, enrollment policy | Authorization policy runtime, access governance review and entitlement operations | Enforce workspace-local references, lifecycle transitions, permission refresh and independent audit readback |
| Agents, installed apps, capabilities and delegations | Agent identity and delegated access negotiation capabilities | Distinguish actor, effective subject, resource owner, consent and expiry |
| Support impersonation and audit | Policy evaluation and identity storage | Separate requester and approver, enforce expiry, revocation and audit visibility |

Personal and global profiles exclude collaborative administration. Collaborative and hybrid permit workspace administration only with current membership. All profiles require scoped operator and personal access. Separate customer and staff bindings even for a shared mailbox. Provider authentication, commerce, message delivery and data export remain host integrations.

Verification must include a host-backed positive read and denied cross-owner read for each resource, invalid transitions, durable readback, concurrent revision conflicts and post-revocation denial. An unsupported command must remain denied until the real backing operation is connected.
