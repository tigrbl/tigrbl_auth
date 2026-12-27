# Administrator password recovery

Enroll each administrator using a mailbox whose ownership you have verified
independently. Bind it to the administrator's persistent user UUID. Changing a
profile email or submitting an email address on the form cannot redirect delivery.
Remove a binding when its owner loses access or leaves the organization.

## Configure the backend

Create a JSON secret outside the repository and Docker build context. Restrict
read access to the backend. Replace every example value before use.

```json
{
  "host": "smtp.example.org",
  "port": 465,
  "username": "recovery@example.org",
  "password": "<relay credential>",
  "sender": "recovery@example.org",
  "recipients": {
    "11111111-1111-4111-8111-111111111111": "verified-admin@example.org"
  }
}
```

Use a relay that accepts authenticated SMTP over implicit TLS and presents a
certificate trusted by the backend. Set `TBA_AUTH_ADMIN_RECOVERY_CONFIG_FILE`
to the absolute path of the secret. For the bundled Compose stack, set that
variable on the host and run the following command from the repository root.

```sh
docker compose -f docker/docker-compose.yml -f docker/docker-compose.admin-recovery.yml up -d --build
```

For a standalone backend, mount the file read-only and set the same variable
to its path inside the service. Enforce HTTPS and request rate limits at the
public ingress. The local development stack alone does not provide those controls.

## Check delivery

Use a test administrator and an inbox you control. Request a reset, open the
message, and enter the one-time token in the console within 15 minutes. Confirm
that a second attempt with the same token fails. Never paste a token or the
configuration into a ticket or log.

Missing or invalid configuration returns HTTP 503 for everyone. When configured,
HTTP 202 acknowledges the request without confirming enrollment or receipt.
Repeated requests in the first minute keep the existing token. If the relay
rejects a message, the backend rolls back the new token and logs a generic
delivery error. Check the relay's delivery status if the email does not arrive.
