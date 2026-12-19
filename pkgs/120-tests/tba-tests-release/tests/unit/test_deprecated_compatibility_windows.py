from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
DEPRECATED = tuple((ROOT / "pkgs").glob("9??-deprecated-*"))


def _deprecated_import_roots() -> set[str]:
    return {
        child.name
        for layer in DEPRECATED
        for package in layer.iterdir()
        if package.is_dir()
        for source in (package / "src",)
        if source.is_dir()
        for child in source.iterdir()
        if child.is_dir()
    }


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    return imported


def test_canonical_packages_do_not_depend_on_compatibility_import_roots() -> None:
    deprecated_roots = _deprecated_import_roots()
    violations: list[str] = []

    for source in (ROOT / "pkgs").rglob("*.py"):
        if any(layer in source.parents for layer in DEPRECATED):
            continue
        used = sorted(_imports(source) & deprecated_roots)
        if used:
            violations.append(f"{source.relative_to(ROOT)}: {', '.join(used)}")

    assert violations == []


def test_compatibility_packages_remain_isolated_until_a_release_boundary() -> None:
    assert len(DEPRECATED) == 3
    for layer in DEPRECATED:
        packages = [p for p in layer.iterdir() if p.is_dir()]
        assert packages
        for package in packages:
            assert (package / "pyproject.toml").is_file()
            assert (package / "src").is_dir()
