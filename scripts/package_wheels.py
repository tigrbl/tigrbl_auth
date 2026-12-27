"""Build the selected distributions once per Python and test only explicit closures."""

import argparse
import hashlib
import json
import subprocess
import sys
import sysconfig
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from monorepo_release import (
    ROOT,
    SUPPORTED_PYTHON_VERSIONS,
    Package,
    _build_wheel,
    _built_local_wheel_path,
    _check_python,
    _find_package,
    _python_tag,
    isolated_dependencies,
    run_isolated_test,
)


def identity() -> dict:
    return {
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "python": sys.implementation.cache_tag,
        "abi": sysconfig.get_config_var("SOABI"),
        "platform": sysconfig.get_platform(),
    }


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(targets: list[Package], directory: Path) -> None:
    # Build targets from sdists even when they also appear as dependencies.
    selected = {package.name: package for package in targets}
    dependencies = [dep for package in targets for dep in isolated_dependencies(package)]
    projects = {dep.name: dep for dep in dependencies} | selected
    directory.mkdir(parents=True, exist_ok=False)

    def build_one(package: Package) -> tuple[str, str]:
        wheel = _build_wheel(package, directory, target=package.name in selected)
        return wheel.name, digest(wheel)

    with ThreadPoolExecutor(max_workers=4) as pool:
        hashes = dict(pool.map(build_one, projects.values()))
    manifest = {"identity": identity(), "targets": sorted(selected), "hashes": hashes}
    (directory / "manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    print(f"Built {len(hashes)} wheels for {len(selected)} targets and {len(dependencies)} dependency uses")


def run_batch(targets: list[Package], directory: Path, version: str) -> int:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["identity"] != identity():
        raise ValueError("Wheelhouse revision, interpreter or platform mismatch")

    def verified(package: Package) -> Path:
        wheel = _built_local_wheel_path(package, directory)
        if digest(wheel) != manifest["hashes"].get(wheel.name):
            raise ValueError(f"Unverified wheel: {wheel.name}")
        return wheel

    failed = []
    for package in targets:
        start = time.monotonic()
        print(f"::group::{package.name} / Python {version}", flush=True)
        try:
            if package.name not in manifest["targets"]:
                raise ValueError(f"Missing target build for {package.name}")
            # Never expose the entire wheelhouse to the resolver. Every package
            # gets a fresh venv, including when an earlier package failed.
            work = ROOT / ".tmp" / "package-isolation" / package.name / _python_tag(version)
            wheels = {dep.name: verified(dep) for dep in isolated_dependencies(package)}
            run_isolated_test(package, work, verified(package), wheels)
            print(f"Verified {package.name} with {len(wheels)} local dependencies in {time.monotonic()-start:.2f}s")
        except (Exception, SystemExit):
            traceback.print_exc()
            failed.append(package.name)
        finally:
            print("::endgroup::", flush=True)
    if failed:
        print("Failed packages:", ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--python-version", choices=SUPPORTED_PYTHON_VERSIONS, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--batch", type=int, help="Test this batch instead of building the wheelhouse")
    args = parser.parse_args()
    _check_python(args.python_version)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    tag = _python_tag(args.python_version)
    if args.batch is None:
        cells = [cell for batch in plan for cell in batch if cell["cell_id"].endswith("-" + tag)]
    else:
        cells = plan[args.batch]
    if not cells or any(cell["cell_id"] != f"{cell['name']}-{tag}" for cell in cells):
        parser.error("Empty plan or incorrect Python version for batch")
    packages = [_find_package(cell["name"]) for cell in cells]
    if args.batch is None:
        build(packages, args.wheelhouse.resolve())
        return 0
    return run_batch(packages, args.wheelhouse.resolve(), args.python_version)


if __name__ == "__main__":
    raise SystemExit(main())
