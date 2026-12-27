from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[5]
PACKAGE_DIR = ROOT / "pkgs" / "075-clients" / "tba-typescript-client-oidc-relying-party"


def test_typescript_rp_t0_package_scaffold_and_workspace_membership() -> None:
    root_manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    manifest = json.loads((PACKAGE_DIR / "package.json").read_text(encoding="utf-8"))

    assert "pkgs/075-clients/tba-typescript-client-oidc-relying-party" in root_manifest["workspaces"]
    assert manifest["name"] == "@tbauth/client-oidc-relying-party"
    assert manifest["type"] == "module"
    assert manifest["exports"]["."]["import"] == "./dist/index.js"
    assert manifest["exports"]["."]["types"] == "./dist/index.d.ts"
    assert manifest["repository"]["directory"] == "pkgs/075-clients/tba-typescript-client-oidc-relying-party"
    assert {"build", "test"} <= set(manifest["scripts"])
    assert (PACKAGE_DIR / "README.md").exists()
    assert (PACKAGE_DIR / "src" / "index.ts").exists()


def test_typescript_rp_t1_node_matrix_workflow_includes_package(tmp_path) -> None:
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "package-node-matrix.yml").read_text(encoding="utf-8"))
    text = (ROOT / ".github" / "workflows" / "package-node-matrix.yml").read_text(encoding="utf-8")
    on = workflow.get("on") or workflow.get(True)

    assert on["workflow_dispatch"]["inputs"]["package"]["type"] == "string"
    assert "python scripts/package_ci.py node" in text
    name = "@tbauth/client-oidc-relying-party"
    output = tmp_path / "matrix.txt"
    subprocess.run(
        [sys.executable, "scripts/package_ci.py", "node", "--package", name],
        cwd=ROOT, check=True, env={**os.environ, "GITHUB_OUTPUT": str(output)},
    )
    rows = dict(line.split("=", 1) for line in output.read_text().splitlines())
    jobs = json.loads(rows["matrix"])
    assert jobs and {job["name"] for job in jobs} == {name}
    assert "TBA_WORKSPACE: ${{ matrix.package.name }}" in text
    for action in ("test", "build"):
        assert f'npm run {action} --if-present -w "$TBA_WORKSPACE"' in text


def test_typescript_rp_t2_npm_release_workflow_uses_provenance() -> None:
    workflow_text = (ROOT / ".github" / "workflows" / "monorepo-npm-package-release.yml").read_text(encoding="utf-8")
    manifest = json.loads((PACKAGE_DIR / "package.json").read_text(encoding="utf-8"))

    assert "@tbauth/client-oidc-relying-party" in workflow_text
    assert '"pkgs/075-clients/tba-typescript-client-oidc-relying-party"' in workflow_text
    assert "cobycloud/actions/actions/npm-publish@" in workflow_text
    assert "cobycloud/actions/actions/npm-publish@main" not in workflow_text
    assert 'provenance: "true"' in workflow_text
    assert manifest["publishConfig"]["access"] == "public"
    assert manifest["publishConfig"]["provenance"] is True
