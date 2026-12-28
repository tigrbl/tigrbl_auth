"""Exercise archived compatibility modules without exposing retired roots to CI."""

import importlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

import pytest


@pytest.fixture
def archived_module(monkeypatch):
    """Link a frozen import name to its migrated owner for one isolated test."""
    pkgs = Path(__file__).resolve().parents[4]
    # Other suites may have changed sys.path during collection. Exercise the
    # isolated file without making any retired distribution importable.
    retired = {src.resolve() for src in pkgs.glob("9??-deprecated-*/*/src")}
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p).resolve() not in retired])

    def load(name: str, aliases: dict[str, str] | None = None):
        root, _, child = name.partition(".")
        paths = list(pkgs.glob(f"9??-deprecated-*/*/src/{root}"))
        assert len(paths) == 1, name
        path = paths[0] / (f"{child}.py" if child else "__init__.py")
        spec = spec_from_file_location(name, path)
        assert spec and spec.loader
        module = module_from_spec(spec)
        with monkeypatch.context() as scope:
            for old, current in (aliases or {}).items():
                scope.setitem(sys.modules, old, importlib.import_module(current))
            scope.setitem(sys.modules, name, module)
            spec.loader.exec_module(module)
        return module

    return load
