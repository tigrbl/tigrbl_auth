"""Active authorization consent for a single client and user."""

from tba_storage_core.tables import Consent


def _active_consent(tenant_id, user_id, client_id, scope="openid profile email"):
    return Consent(
        tenant_id=tenant_id,
        user_id=user_id,
        client_id=client_id,
        scope=scope,
        state="active",
    )
