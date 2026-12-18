"""Reconcile manifest dependencies with the authored TBA layout and domain rules."""

from __future__ import annotations

import argparse
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.package_layer_policy import load_layer_policy
except ModuleNotFoundError:
    from package_layer_policy import load_layer_policy

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.toml"
_DEPENDENCY_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_NUMBERED_LAYER = re.compile(r"^[0-9]{3}-[a-z][a-z0-9-]*$")


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass(frozen=True)
class Package:
    name: str
    path: str
    layer: str
    local_dependencies: tuple[str, ...]
    same_layer_dependencies: tuple[str, ...]
    order: int


def discover() -> tuple[Package, ...]:
    raw: dict[str, tuple[str, str, tuple[str, ...]]] = {}
    for layer_dir in (ROOT / "pkgs").iterdir():
        if (
            layer_dir.is_dir()
            and layer_dir.name[0].isdigit()
            and not _NUMBERED_LAYER.fullmatch(layer_dir.name)
        ):
            raise ValueError(
                f"numbered package layer must have three digits: {layer_dir.name}"
            )
    for pyproject in sorted((ROOT / "pkgs").glob("*/*/pyproject.toml")):
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        project = data.get("project", {})
        declared_name = project.get("name")
        if not declared_name:
            continue
        name = _normalize(str(declared_name))
        if name in raw:
            raise ValueError(f"duplicate package name: {name}")
        dependency_names = []
        for declaration in project.get("dependencies", []):
            match = _DEPENDENCY_NAME.match(str(declaration))
            if match:
                dependency_names.append(_normalize(match.group(1)))
        relative = pyproject.parent.relative_to(ROOT).as_posix()
        raw[name] = (
            relative,
            pyproject.relative_to(ROOT).parts[1],
            tuple(dependency_names),
        )

    local_dependencies = {
        name: tuple(
            sorted({dependency for dependency in declared if dependency in raw})
        )
        for name, (_, _, declared) in raw.items()
    }
    same_layer_dependencies = {
        name: tuple(
            dependency
            for dependency in local_dependencies[name]
            if raw[dependency][1] == layer
        )
        for name, (_, layer, _) in raw.items()
    }

    catalog = tomllib.loads(INDEX.read_text(encoding="utf-8"))
    if catalog["schema_version"] != "2.0.0":
        raise ValueError("expected Index TOML layout 2.0.0")
    declared_layers = {item["path"] for item in catalog["layers"]}
    physical_layers = {
        folder.relative_to(ROOT).as_posix() for folder in (ROOT / "pkgs").iterdir()
        if folder.is_dir() and _NUMBERED_LAYER.fullmatch(folder.name)
    }
    if declared_layers != physical_layers:
        raise ValueError(f"reconcile package layers: {sorted(declared_layers ^ physical_layers)}")
    declared = {item["id"]: item for item in catalog["packages"]}
    if declared.keys() != raw.keys():
        raise ValueError(f"reconcile registered packages: {sorted(declared.keys() ^ raw.keys())}")
    for name, item in declared.items():
        if item.get("ecosystem") != "pypi":
            raise ValueError(f"{name}: expected PyPI ecosystem")
        if type(item.get("order")) is not int or item["order"] < 0:
            raise ValueError(f"{name}: expected explicit nonnegative package order")
        if "name" in item or "dependencies" in item:
            raise ValueError(f"{name}: declare name and dependencies in pyproject.toml")
    orders = {name: item["order"] for name, item in declared.items()}
    policy = load_layer_policy()
    for name, (path, layer, _) in raw.items():
        if (declared[name]["path"], declared[name]["layer"]) != (path, layer):
            raise ValueError(f"{name}: expected {declared[name]['path']}, discovered {path}")
        for dependency in local_dependencies[name]:
            target_layer = raw[dependency][1]
            if target_layer not in policy.rules_by_consumer[layer].allowed_target_layers:
                raise ValueError(f"{name} -> {dependency}: forbidden layer dependency")
            if target_layer == layer and orders[dependency] >= orders[name]:
                raise ValueError(f"{name} -> {dependency}: expected strictly lower order")

    return tuple(
        Package(
            name=name,
            path=raw[name][0],
            layer=raw[name][1],
            local_dependencies=local_dependencies[name],
            same_layer_dependencies=same_layer_dependencies[name],
            order=orders[name],
        )
        for name in sorted(raw, key=lambda item: (raw[item][1], orders[item], item))
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="validate declared placement and order")
    parser.parse_args()
    packages = discover()
    print(f"Validated {len(packages)} package placements and TBA dependency rules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
