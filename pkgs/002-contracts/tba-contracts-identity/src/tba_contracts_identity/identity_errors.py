"""Failure types shared across scoped identity operations."""


class IdentityConflict(RuntimeError):
    """The requested change violates an identity state or binding constraint."""
