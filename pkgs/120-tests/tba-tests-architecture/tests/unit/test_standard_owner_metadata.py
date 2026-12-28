from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from tba_primitives_identity.standards import StandardOwner, describe_owner


REPO_ROOT = Path(__file__).resolve().parents[5]
PRIMITIVES_STANDARDS_PATH = (
    REPO_ROOT
    / "pkgs"
    / "000-primitives"
    / "tba-primitives-identity"
    / "src"
    / "tba_primitives_identity"
    / "standards.py"
)


def test_describe_owner_uses_consistent_payload_shape() -> None:
    owner = StandardOwner(
        label="RFC 0000",
        title="Example Standard",
        runtime_status="example-runtime",
        public_surface=("/example",),
        notes="Example notes.",
    )

    payload = describe_owner(owner, spec_url="https://example.test/spec")

    assert payload == {
        "label": "RFC 0000",
        "title": "Example Standard",
        "runtime_status": "example-runtime",
        "public_surface": ["/example"],
        "notes": "Example notes.",
        "organization": None,
        "version": None,
        "status": None,
        "specification_uri": None,
        "protocol_tags": [],
        "claimable": False,
        "spec_url": "https://example.test/spec",
    }


def test_standard_owner_is_immutable() -> None:
    owner = StandardOwner(
        label="RFC 0000",
        title="Example Standard",
        runtime_status="example-runtime",
        public_surface=("/example",),
        notes="Example notes.",
    )

    with pytest.raises(FrozenInstanceError):
        owner.label = "changed"  # type: ignore[misc]


def test_standard_owner_is_defined_only_in_identity_primitives() -> None:
    definitions = [
        path
        for path in (REPO_ROOT / "pkgs").rglob("*.py")
        if any(
            isinstance(node, ast.ClassDef) and node.name == "StandardOwner"
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig")))
        )
    ]

    assert definitions == [PRIMITIVES_STANDARDS_PATH]
