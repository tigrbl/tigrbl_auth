from __future__ import annotations

import importlib
import tomllib
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[5]
TAXONOMY = ROOT / "architecture" / "base-package-taxonomy.yaml"
BASES = ROOT / "pkgs" / "005-bases"


def _package_names(section: dict[str, str]) -> set[str]:
    return set(section.values())


def test_canonical_base_packages_exist_and_are_unique() -> None:
    data = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    families = data["families"]
    declared: list[str] = []
    for section in families.values():
        declared.extend(section.values())
    assert len(declared) == len(set(declared))
    for package in declared:
        assert (BASES / package / "pyproject.toml").is_file(), package


def test_compatibility_aggregates_depend_on_canonical_owners() -> None:
    data = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    for section in ("compatibility_aggregates", "retired_aggregates"):
        for aggregate, spec in data[section].items():
            canonical = spec["canonical"]
            owners = (canonical,) if isinstance(canonical, str) else tuple(canonical)
            if section == "retired_aggregates":
                (manifest,) = (ROOT / "pkgs").glob(f"9??-deprecated-*/{aggregate}/pyproject.toml")
            else:
                manifest = BASES / aggregate / "pyproject.toml"
            metadata = tomllib.loads(manifest.read_text(encoding="utf-8"))
            dependencies = {d.split("==")[0] for d in metadata["project"]["dependencies"]}
            assert set(owners) <= dependencies, aggregate


def test_canonical_and_compatibility_exports_are_identical(archived_module) -> None:
    pairs = {
        "tba_bases_identity_claims": "tba_bases_claim",
        "tba_bases_identity_authenticator": "tba_bases_authenticator",
        "tba_bases_public_key_authenticator": "tba_bases_public_key_authentication",
        "tba_bases_security_artifact": "tba_bases_protected_artifact",
    }
    for compatibility_name, canonical_name in pairs.items():
        with pytest.warns(DeprecationWarning):
            compatibility = archived_module(compatibility_name)
        canonical = importlib.import_module(canonical_name)
        for name in canonical.__all__:
            assert getattr(compatibility, name) is getattr(canonical, name)


def test_model_normalization_is_owned_by_layer_zero() -> None:
    compatibility = importlib.import_module("tba_bases_identity_model")
    primitives = importlib.import_module("tba_primitives_identity")
    for name in ("clean_mapping", "clean_tuple", "new_model_id", "required_text"):
        assert getattr(compatibility, name) is getattr(primitives, name)
