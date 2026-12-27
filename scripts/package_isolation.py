"""Run each selected package in a separate uv environment, sharing only the download cache."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import time

from monorepo_release import (
    ROOT, SUPPORTED_PYTHON_VERSIONS, TESTKIT_PACKAGE_NAME, Package, _check_python, _find_package,
    _load_pyproject, discover_packages, _normalize_dist_name,
    _local_dependency_closure, _python_tag, check_package_environment, install_local_projects,
)


def isolated_command(directory: Path) -> list[str]:
    # TBA's root is an aggregate project. Never sync it into a member's runtime.
    return [
        "uv", "run", "--directory", str(directory), "--isolated", "--no-project",
        "--python", sys.executable, "--", "python",
    ]


def prepare_sources(dependencies: list[Package]) -> list[Package]:
    """Load only simple src-layout dependencies. Install the target and other layouts normally."""

    sources, install = [], []
    for dep in dependencies:
        path = ROOT / dep.path
        data = _load_pyproject(path / "pyproject.toml")
        project = data["project"]
        if (
            data["build-system"].get("build-backend") == "poetry.core.masonry.api"
            and data["build-system"]["requires"] == ["poetry-core>=2.2.0,<3.0.0"]
            and data.get("tool", {}).get("poetry") == {"packages": [{"include": dep.import_root, "from": "src"}]}
            and (path / "src" / dep.import_root).is_dir()
            and not any(k in project for k in ("scripts", "gui-scripts", "dynamic"))
        ):
            sources.append(str(path))
        else:
            install.append(dep)
    if sources:
        # Run Poetry outside the test interpreter so no build plugins or their
        # dependencies can satisfy missing imports in the package under test.
        subprocess.run([
            "uv", "run", "--isolated", "--no-project", "--python", sys.executable,
            "--with", "poetry-core>=2.2.0,<3.0.0", "python", "-I",
            str(ROOT / "scripts/prepare_package_sources.py"), sysconfig.get_path("purelib"),
        ], input=json.dumps(sources), text=True, check=True)
        print(f"Prepared {len(sources)} declared dependency sources", flush=True)
    return install


def verify_closure(projects: list[Package]) -> None:
    # Read from the newly installed environment, including editable metadata.
    from importlib.metadata import distributions

    local = {_normalize_dist_name(p.name) for p in discover_packages(include_deprecated=True)}
    expected = {_normalize_dist_name(p.name) for p in projects}
    installed = {_normalize_dist_name(d.name) for d in distributions()}
    unexpected = (installed & local) - expected
    missing = expected - installed
    if unexpected or missing or "tba-workspace" in installed:
        raise RuntimeError(f"Incorrect isolated environment: {unexpected=}, {missing=}")


def check_runtime(name: str) -> int:
    if sys.prefix == sys.base_prefix or os.environ.get("TBA_CI_PARENT_PREFIX") in (None, sys.prefix):
        raise RuntimeError("Expected a disposable uv environment")
    package = _find_package(name)
    if Path.cwd().resolve() != (ROOT / package.path).resolve():
        raise RuntimeError("Incorrect package directory")
    python = Path(sys.executable)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        deps = _local_dependency_closure(package)
        # The identity suite subsequently installs its own aggregate harness.
        projects = [package, *(deps if name == TESTKIT_PACKAGE_NAME else prepare_sources(deps))]
        install_local_projects(python, work, projects)
        verify_closure([package, *deps])
        print(f"Isolated {name} in {sys.prefix} with {len(deps)} local dependencies", flush=True)
        return check_package_environment(package, python, work)


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--runtime":
        return check_runtime(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--python-version", choices=SUPPORTED_PYTHON_VERSIONS, required=True)
    parser.add_argument("--batch", type=int, required=True)
    args = parser.parse_args()
    _check_python(args.python_version)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if not 0 <= args.batch < len(plan):
        parser.error("Invalid package batch")
    cells = plan[args.batch]
    tag = _python_tag(args.python_version)
    if not cells or any(cell["cell_id"] != f"{cell['name']}-{tag}" for cell in cells):
        parser.error("Empty plan or incorrect Python version for batch")
    failed = []
    for cell in cells:
        package = _find_package(cell["name"])
        print(f"::group::{package.name} / Python {args.python_version}", flush=True)
        start = time.monotonic()
        command = isolated_command(ROOT / package.path)
        env = os.environ.copy()
        for key in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME"):
            env.pop(key, None)
        env["TBA_CI_PARENT_PREFIX"] = sys.prefix
        env["PYTHONNOUSERSITE"] = "1"
        env.setdefault("UV_CONCURRENT_BUILDS", "3")
        result = subprocess.run(
            [*command, str(Path(__file__).resolve()), "--runtime", package.name], env=env,
        )
        if result.returncode:
            failed.append(package.name)
        print(f"{package.name} took {time.monotonic()-start:.2f}s", flush=True)
        print("::endgroup::", flush=True)
    if failed:
        print("Failed packages:", ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
