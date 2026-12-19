"""Composable policy-administration capability."""

from collections.abc import Callable
from typing import Any

from tba_concrete_capability import Capability
from tba_contracts_identity.capabilities import (
    CapabilityDefinition,
    CapabilityOperation,
)


class PolicyAdministrationCapability(Capability):
    def __init__(
        self,
        administer: Callable[..., Any],
        *,
        create_group: Callable[[str], Any] | None = None,
        update_group: Callable[[str, str], Any] | None = None,
        retire_group: Callable[[str], Any] | None = None,
        add_group_member: Callable[[str, str], Any] | None = None,
        remove_group_member: Callable[[str, str], Any] | None = None,
        create_role: Callable[[str], Any] | None = None,
        update_role: Callable[[str, str], Any] | None = None,
        retire_role: Callable[[str], Any] | None = None,
        grant_role: Callable[[str, str], Any] | None = None,
        revoke_role: Callable[[str], Any] | None = None,
        grant_permission: Callable[[str, str], Any] | None = None,
        revoke_permission: Callable[[str, str], Any] | None = None,
        simulate: Callable[..., Any] | None = None,
    ) -> None:
        self._administer = administer
        self._simulate = simulate
        super().__init__(
            CapabilityDefinition("policy.administration", "1.0"),
            operations={
                "create_group": CapabilityOperation(
                    target=create_group, required=False, delegated=True
                ),
                "update_group": CapabilityOperation(
                    target=update_group, required=False, delegated=True
                ),
                "retire_group": CapabilityOperation(
                    target=retire_group, required=False, delegated=True
                ),
                "add_group_member": CapabilityOperation(
                    target=add_group_member, required=False, delegated=True
                ),
                "remove_group_member": CapabilityOperation(
                    target=remove_group_member, required=False, delegated=True
                ),
                "create_role": CapabilityOperation(
                    target=create_role, required=False, delegated=True
                ),
                "update_role": CapabilityOperation(
                    target=update_role, required=False, delegated=True
                ),
                "retire_role": CapabilityOperation(
                    target=retire_role, required=False, delegated=True
                ),
                "grant_role": CapabilityOperation(
                    target=grant_role, required=False, delegated=True
                ),
                "revoke_role": CapabilityOperation(
                    target=revoke_role, required=False, delegated=True
                ),
                "grant_permission": CapabilityOperation(
                    target=grant_permission, required=False, delegated=True
                ),
                "revoke_permission": CapabilityOperation(
                    target=revoke_permission, required=False, delegated=True
                ),
                "administer": CapabilityOperation(
                    target=self.administer, delegated=True
                ),
                "simulate": CapabilityOperation(
                    target=self.simulate if simulate is not None else None,
                    required=False,
                    delegated=True,
                ),
            },
        )

    def administer(self, *args: Any, **kwargs: Any) -> Any:
        return self._administer(*args, **kwargs)

    def simulate(self, *args: Any, **kwargs: Any) -> Any:
        if self._simulate is None:
            raise NotImplementedError("policy simulation operation is not bound")
        return self._simulate(*args, **kwargs)


__all__ = ["PolicyAdministrationCapability"]
