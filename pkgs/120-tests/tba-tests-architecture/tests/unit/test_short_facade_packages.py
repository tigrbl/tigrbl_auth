from __future__ import annotations

import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[5]


@pytest.mark.parametrize("name", ["tba", "tbauth"])
def test_short_facade_is_a_dependency_free_planning_package(name: str) -> None:
    package = ROOT / "pkgs" / "070-facade" / name
    metadata = tomllib.loads((package / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["project"]["name"] == name
    assert metadata["project"]["version"] == {"tba": "0.1.1.dev1", "tbauth": "0.1.1.dev2"}[name]
    assert metadata["project"]["dependencies"] == []
    assert "Development Status :: 1 - Planning" in metadata["project"]["classifiers"]
    if name == "tba":
        assert metadata["build-system"]["build-backend"] == "uv_build"
    else:
        assert metadata["build-system"]["build-backend"] == "poetry.core.masonry.api"
        assert metadata["tool"]["poetry"]["packages"] == [{"include": name, "from": "src"}]
    assert (package / "src" / name / "__init__.py").is_file()
