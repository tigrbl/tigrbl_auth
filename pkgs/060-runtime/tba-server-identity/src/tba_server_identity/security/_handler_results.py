"""Shape normalization and filtering for runtime handler results."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _created_item(value: Any) -> Any:
    if isinstance(value, dict):
        for key in ("item", "result", "data"):
            if key in value:
                return value[key]
    return value


def _list_items(result: Any) -> list[Any]:
    if isinstance(result, Mapping) and isinstance(result.get("items"), list):
        result = result["items"]
    elif hasattr(result, "items"):
        result = result.items
    if isinstance(result, list):
        return result
    if isinstance(result, tuple):
        return list(result)
    if result is None:
        return []
    return [result]


def _value_matches(actual: Any, expected: Any) -> bool:
    if actual == expected:
        return True
    if actual is None or expected is None:
        return False
    return str(actual) == str(expected)


def _matches_filters(row: Any, filters: Mapping[str, Any]) -> bool:
    for key, expected in filters.items():
        if not hasattr(row, key):
            continue
        if not _value_matches(getattr(row, key, None), expected):
            return False
    return True
