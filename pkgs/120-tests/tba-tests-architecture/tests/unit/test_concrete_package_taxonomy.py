from __future__ import annotations

import ast
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[5]
CONCRETE = ROOT / "pkgs" / "010-concrete"
TAXONOMY = ROOT / "architecture" / "concrete-package-taxonomy.yaml"


def _imports(path: Path) -> set[str]:
    roots: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    return roots


def test_declared_canonical_concrete_packages_exist() -> None:
    data = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    for spec in data["families"].values():
        for package in spec.get("packages", ()):
            assert (CONCRETE / package / "pyproject.toml").is_file(), package


def test_layer_10_never_imports_higher_layers() -> None:
    # Match import roots, not fragments such as "_api_" in credential_api_key.
    forbidden = {
        src.name
        for layer in (ROOT / "pkgs").iterdir()
        if layer.is_dir() and "020-" <= layer.name < "990-"
        for src in layer.glob("*/src/*")
        if (src / "__init__.py").is_file()
    }
    assert "tba_runtime_identity" in forbidden
    for path in sorted(CONCRETE.rglob("*.py")):
        if "tests" not in path.parts:
            assert not _imports(path) & forbidden, path


def test_identity_and_authentication_credential_packages_use_canonical_bases() -> None:
    data = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    for package in data["families"]["identity"]["packages"]:
        metadata = (CONCRETE / package / "pyproject.toml").read_text(encoding="utf-8")
        assert "tba-bases-identity" in metadata, package
    credential_packages = sorted(
        set(CONCRETE.glob("tba-concrete-credential-*"))
        | set(CONCRETE.glob("tba-concrete-*-credential"))
    )
    credential_use = set(data["families"]["credential_use"]["packages"])
    assert credential_packages
    digital = set(data["families"]["digital_credential"]["packages"])
    for package in credential_packages:
        metadata = (package / "pyproject.toml").read_text(encoding="utf-8")
        expected = (
            "tba-bases-digital-credential"
            if package.name in digital
            else "tba-bases-authentication-credential"
        )
        if package.name in credential_use:
            expected = "tba-bases-credential-use"
        assert expected in metadata, package.name
