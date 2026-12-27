# OpenID Connect CIBA Core 1.0

The optional provider and relying-party implementation lives in `tba_protocol_oidc.standards.ciba`. It supports the [OpenID CIBA Core protocol](https://openid.net/specs/openid-client-initiated-backchannel-authentication-core-1_0.html). No login endpoint is enabled by default.

## Provider composition

1. Construct one `Client` per confidential client using `Client.register(client_id, metadata, allowed_scopes)`. Verify the registered notification endpoint and ownership out of band. Restrict callback egress to authorized addresses. Do not follow redirects.
2. Create one `Provider` per HTTPS issuer. Supply a resolver that verifies and maps each supported hint to a subject. Reject hints from other issuers or audiences and enforce age, consent, assurance and tenant policies. Only accept signed requests via a verifier pinned to the registered algorithm and client key. The provider checks the JWT time window, issuer, audience and replay ID. The default profile uses unsigned requests authenticated at the TLS endpoint and does not support user codes.
3. Mount HTTPS POST /bc-authorize and dispatch the CIBA grant at POST /token to `endpoint`. Pass the raw form body, content type and Authorization header. Authenticate the confidential client with its registered method. Never treat a form client_id as proof of identity. Forward the returned HTTP status, headers and JSON. Keep other grants with their existing processors. Enable the enable_ciba discovery flag only when both routes are present.
4. Send the returned challenge to a pre-enrolled device via an authenticated channel. A binding message is a visual comparison and cannot authorize a transaction. Verify user identity, challenge, transaction context, consent and required assurance before calling `decide`. Keep this function private. For Ping and Push call `notify` with an HTTPS POST transport. A 5xx or network failure allows retry with the same payload. Stop on expiration or terminal errors.
5. Supply an access token issuer and a signed ID token issuer using a SHA-256 JWS algorithm (RS256, ES256 or PS256). Publish and rotate the signing keys via the existing OP key infrastructure. Tokens and notification secrets are sensitive.

## Durable provider and device inbox

Pass `store=SQLiteState(path, AESGCM(key)), route_devices=True` to the provider. Import `SQLiteState` from `tba_durability_oidc_state.operations.sqlite_state` and `AESGCM` from `cryptography.hazmat.primitives.ciphers.aead` in the host. Provision an independent random 256-bit key from protected storage. All workers must share that key, issuer, registration configuration, clock policy and local database. Protect the directory and its backups against modification and rollback. Losing the key makes pending operations unreadable.

SQLite serializes writes with BEGIN IMMEDIATE. One encrypted snapshot per issuer holds bounded requests, signed-request replay IDs, device registrations, polling limits, decisions and callback retries. This favors modest single-host workloads. The default without a store remains process-local. Browser session state and RP transactions belong to the relying party.

1. After trusted device enrollment, call `enroll(subject, credential_id, clients, expires_at=...)` with an opaque credential identifier encoded as a string. Securely provision the returned random bearer once. The provider stores its digest. Only one active route per subject and client is allowed. Call `revoke(token)` to disable that enrollment. Replacement devices cannot inherit old requests.
2. Starting a request atomically queues it for the matching device. Use a no-op endpoint on_request hook for pull delivery. Authenticate the HTTPS device channel with the bearer. Project `inbox(token)` into display fields and an opaque device transaction. Keep auth_req_id at the OP.
3. Call `complete(token, transaction, verify)` with a trusted verifier receiving the stored challenge, transaction and enrolled credential ID. Verify a transaction-bound assertion including the displayed context. Return True for approval or False for authenticated denial. Raise on invalid proof. Direct decide is disabled for routed challenges. Keep verification local and bounded because it runs inside the transaction.
4. Schedule retries from `notifications()` and call `notify` with a transport timeout under 30 seconds. A crashed attempt becomes claimable after its 30-second lease. Network delivery is at least once until expiry or terminal response. Deduplicate callbacks by transaction and make external token issuance idempotent using auth_req_id. The host owns scheduling, rate limits and key rotation.

## Relying party

Keep a separate `Transaction` per browser operation server-side. Pin the issuer, client, expected subject and JOSE verification policy. Use `parameters` for the request and `accepted` for the successful response. Bind the transaction to a random HttpOnly browser cookie. Never send tokens or auth_req_id to the page.

- Poll calls `exchange` with an authenticated token POST and observes next_poll. Continue only for authorization_pending or slow_down.
- Ping verifies `callback` before `exchange`.
- Push verifies the bearer, signed ID token, transaction ID, access token and any refresh token in `callback`. It never calls the token endpoint.

Route callbacks by the pending identifier, require HTTPS POST JSON and return 204 for accepted notifications, 401 on invalid bearer and 400 for malformed content. Verify the ID token signature with a pinned issuer and algorithm in verify_id. Create the application session only for the bound browser after verification. Rotate the cookie on success.
