"""Selection and ordering of operator resource records."""

from __future__ import annotations

import copy
import json
from .paths import FilterSpec
from typing import Any, Mapping


def matches_record(record: Mapping[str, Any], spec: FilterSpec) -> bool:
    if spec.status_filter and str(record.get("status")) != str(spec.status_filter):
        return False
    if spec.filter_expr:
        term = str(spec.filter_expr).strip().lower()
        haystacks = [
            str(record.get("id", "")).lower(),
            str(record.get("status", "")).lower(),
            str(record.get("tenant", "")).lower(),
            json.dumps(record.get("data", {}), sort_keys=True).lower(),
        ]
        data = record.get("data") or {}
        if isinstance(data, Mapping):
            for key in (
                "name",
                "display_name",
                "tenant_id",
                "client_id",
                "username",
                "email",
                "kid",
                "software_id",
            ):
                haystacks.append(str(data.get(key, "")).lower())
        if not any(term in item for item in haystacks):
            return False
    return True


def sort_records(
    records: list[dict[str, Any]], sort_key: str = "id"
) -> list[dict[str, Any]]:
    def _sort_value(item: Mapping[str, Any]) -> tuple[str, str]:
        data = item.get("data") if isinstance(item.get("data"), Mapping) else {}
        primary = data.get(sort_key, item.get(sort_key, ""))
        return (str(primary or ""), str(item.get("id", "")))

    return [copy.deepcopy(dict(item)) for item in sorted(records, key=_sort_value)]
