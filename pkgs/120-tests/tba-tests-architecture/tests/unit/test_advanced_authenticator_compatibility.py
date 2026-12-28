import pytest
from tba_auth.services.advanced_identity_plane import (
    AdvancedAuthenticatorRegistry,
)


def test_deprecated_advanced_authenticator_registry_reexports_admin_surface(archived_module):
    with pytest.warns(DeprecationWarning):
        legacy = archived_module(
            "tigrbl_identity_admin_advanced_authenticator_registry",
            {"tigrbl_identity_admin._advanced_identity_plane.authenticators":
             "tba_runtime_identity_administration._advanced_identity_plane.authenticators"},
        )

    assert legacy.AdvancedAuthenticatorRegistry is AdvancedAuthenticatorRegistry
