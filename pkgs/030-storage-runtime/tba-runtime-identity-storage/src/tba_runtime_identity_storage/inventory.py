"""Collected runtime specifications for canonical identity tables."""

from __future__ import annotations

from tba_storage_core.tables import TABLE_MODELS
from tigrbl_concrete.factories import deriveTableSpec

from .tables import DURABLE_RUNTIME_TABLE_SPECS

RUNTIME_TABLES = tuple(TABLE_MODELS)
RUNTIME_TABLE_BY_NAME = {table.__name__: table for table in RUNTIME_TABLES}
_registered = {spec.model: spec for spec in DURABLE_RUNTIME_TABLE_SPECS}
RUNTIME_TABLE_SPECS = tuple(
    _registered.get(table) or deriveTableSpec(table) for table in RUNTIME_TABLES
)
RUNTIME_TABLE_SPEC_BY_NAME = {
    table.__name__: spec for table, spec in zip(RUNTIME_TABLES, RUNTIME_TABLE_SPECS)
}
RUNTIME_OPERATION_BY_ALIAS = {
    (table.__name__, operation.alias): operation
    for table, spec in zip(RUNTIME_TABLES, RUNTIME_TABLE_SPECS)
    for operation in spec.ops
}

__all__ = [
    "RUNTIME_OPERATION_BY_ALIAS",
    "RUNTIME_TABLE_BY_NAME",
    "RUNTIME_TABLE_SPEC_BY_NAME",
    "RUNTIME_TABLE_SPECS",
    "RUNTIME_TABLES",
]
