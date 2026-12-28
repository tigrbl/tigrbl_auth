from __future__ import annotations

import tba_runtime_identity_administration.bootstrap as bootstrap
from tba_storage_core.tables import User


def test_user_storage_does_not_materialize_a_bootstrap_secret() -> None:
    assert not hasattr(User, "DEFAULT_ROWS")
    assert not hasattr(User, "ensure_bootstrapped")
    assert not hasattr(bootstrap, "DEFAULT_BOOTSTRAP_SUPERUSER_PASSWORD")
