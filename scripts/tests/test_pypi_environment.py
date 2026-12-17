"""Check trusted publishing against the actual release workflow."""

from pathlib import Path
import re

import yaml


WORKFLOW = (
    Path(__file__).parents[2] / ".github/workflows/monorepo-package-release-trusted.yml"
)
RELEASE = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
JOBS = RELEASE["jobs"]


def test_shared_and_project_scoped_environments():
    inputs = RELEASE["on"]["workflow_dispatch"]["inputs"]
    assert inputs["project_scoped"]["type"] == "boolean"
    assert inputs["project_scoped"]["default"] == "false"
    publish = JOBS["publish-dispatch-package"]
    assert publish["environment"]["name"] == (
        "${{ inputs.project_scoped && format('pypi-{0}', inputs.package) || 'pypi' }}"
    )
    guard = next(
        step
        for step in JOBS["bump-package-versions"]["steps"]
        if step.get("env", {}).get("RELEASE_PACKAGE") == "${{ inputs.package }}"
    )
    assert guard["if"] == "${{ inputs.project_scoped }}"
    assert '"$RELEASE_PACKAGE" == "all"' in guard["run"]
    assert '! "$RELEASE_PACKAGE" =~ ^[a-z0-9][a-z0-9-]*$' in guard["run"]
    assert "exit 1" in guard["run"]


def test_publish_job_uses_oidc_for_the_built_package():
    assert RELEASE["permissions"].get("id-token") != "write"
    assert [
        name
        for name, job in JOBS.items()
        if job.get("permissions", {}).get("id-token") == "write"
    ] == ["publish-dispatch-package"]
    publish = JOBS["publish-dispatch-package"]
    assert "build-dispatch-package" in publish["needs"]
    download = next(
        s
        for s in publish["steps"]
        if s.get("uses", "").startswith("actions/download-artifact@")
    )
    upload = next(
        s
        for s in publish["steps"]
        if re.fullmatch(
            r"cobycloud/actions/actions/pypi-trusted-publish@[a-f0-9]{40}",
            s.get("uses", ""),
        )
    )
    assert (
        download["with"]["path"]
        == upload["with"]["packages-dir"]
        == "dist/${{ steps.package.outputs.name }}"
    )
