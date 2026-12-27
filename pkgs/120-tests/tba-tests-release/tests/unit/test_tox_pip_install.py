from __future__ import annotations

import pytest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[5]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.tox_pip_install import LocalProject, discover_local_projects, rewrite_install_args


def test_tox_uses_selected_interpreter_and_translates_force_reinstall(monkeypatch):
    from scripts import tox_pip_install as installer
    from unittest.mock import Mock

    run = Mock(return_value=Mock(returncode=7))
    monkeypatch.setattr(installer.subprocess, "run", run)
    monkeypatch.setattr(installer, "discover_local_projects", lambda: {})
    assert installer.main(["--force-reinstall", "--no-deps", "pkg.whl"]) == 7
    run.assert_called_once_with(
        ["uv", "pip", "install", "--python", sys.executable, "--no-sources",
         "--link-mode", "copy", "--reinstall", "--no-deps", "pkg.whl"],
        cwd=ROOT,
    )


def test_tox_pip_install_rewrites_first_party_pins_to_local_paths() -> None:
    projects = {
        "tba-protocol-oauth": LocalProject(
            name="tba-protocol-oauth",
            version="0.4.0.dev2",
            path=Path("pkgs/050-protocols/tba-protocol-oauth"),
        ),
        "tba-runtime-identity": LocalProject(
            name="tba-runtime-identity",
            version="0.4.0.dev2",
            path=Path("pkgs/060-runtime/tba-runtime-identity"),
        ),
    }

    assert rewrite_install_args(
        [
            "tba-protocol-oauth==0.4.0.dev2",
            "tba-runtime-identity[uvicorn]==0.4.0.dev2",
            "httpx==0.28.1",
        ],
        projects,
    ) == [
        str(Path("pkgs/050-protocols/tba-protocol-oauth")),
        f"{Path('pkgs/060-runtime/tba-runtime-identity')}[uvicorn]",
        "httpx==0.28.1",
    ]


def test_tox_pip_install_rejects_stale_first_party_pin() -> None:
    projects = {
        "tba-protocol-oauth": LocalProject(
            name="tba-protocol-oauth",
            version="0.4.0.dev2",
            path=Path("pkgs/050-protocols/tba-protocol-oauth"),
        )
    }

    with pytest.raises(SystemExit, match="does not match local pyproject version"):
        rewrite_install_args(["tba-protocol-oauth==0.4.0.dev1"], projects)


def test_tox_pip_install_leaves_external_and_marker_requirements_unchanged() -> None:
    assert rewrite_install_args(
        [
            "httpx==0.28.1",
            "colorama==0.4.6; platform_system == 'Windows'",
        ],
        {},
    ) == [
        "httpx==0.28.1",
        "colorama==0.4.6; platform_system == 'Windows'",
    ]


def test_workspace_runner_extras_resolve_to_current_local_runtime() -> None:
    import tomllib

    projects = discover_local_projects()
    root = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extras = root["project"]["optional-dependencies"]
    runtime = projects["tba-runtime-identity"]
    assert not runtime.path.is_absolute()
    assert (ROOT / runtime.path / "pyproject.toml").is_file()
    for name in ("uvicorn", "hypercorn", "tigrcorn", "servers"):
        assert rewrite_install_args(extras[name], projects) == [f"{runtime.path}[{name}]"]
