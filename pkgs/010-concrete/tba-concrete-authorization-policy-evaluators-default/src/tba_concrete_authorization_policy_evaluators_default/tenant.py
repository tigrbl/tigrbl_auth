"""Evaluate unconditional tenant role permissions with deny precedence."""


def effective_actions(facts):
    allowed, denied = set(), set()
    for action, effect, conditions, valid_from, expires_at in facts:
        if conditions or valid_from or expires_at:
            raise PermissionError("conditional grant requires a configured evaluator")
        if effect not in ("allow", "deny"):
            raise PermissionError("unknown permission effect")
        (allowed if effect == "allow" else denied).add(action)
    return frozenset(allowed - denied)
