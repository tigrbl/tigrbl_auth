"""Compose tenant-scoped evaluation from the configured decision point and grant facts."""

from tba_capability_policy_evaluation import (
    EvaluationTarget,
    PolicyEvaluationCapability,
)
from tba_concrete_authorization_policy_evaluators_default.tenant import (
    effective_actions,
)
from tba_durability_authorization_policy.rbac import bind_policy


def tenant_policy_evaluation(session, tenant_id: str, *, evaluate: EvaluationTarget):
    policy = bind_policy(session, tenant_id)

    async def actions(principal_id: str):
        return effective_actions(await policy.permission_facts(principal_id))

    return PolicyEvaluationCapability(evaluate, effective_actions=actions)
