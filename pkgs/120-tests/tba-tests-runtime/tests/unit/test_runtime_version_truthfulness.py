from __future__ import annotations

from pathlib import Path
import tomllib

from tba_app_backend_core.app import _runtime_package_version


ROOT = Path(__file__).resolve().parents[5]


def test_runtime_package_version_matches_pyproject_version() -> None:
    project = ROOT / "pkgs/090-backend-apps/tba-app-backend-core/pyproject.toml"
    metadata = tomllib.loads(project.read_text(encoding="utf-8"))["project"]
    assert metadata["name"] == "tba-app-backend-core"
    assert _runtime_package_version() == metadata["version"]
