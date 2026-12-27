"""Keep queueing outside the matrix and the protected contract check intact."""

from pathlib import Path

import yaml


WORKFLOWS = Path(__file__).resolve().parents[5] / ".github" / "workflows"


def workflow(name):
    data = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8"))
    if True in data:  # PyYAML reads an unquoted 'on' as a YAML 1.1 boolean.
        data["on"] = data.pop(True)
    return data


def test_updates_and_closes_preempt_only_their_own_pr():
    pr = workflow("pr")
    assert set(pr["on"]["pull_request"]["types"]) == {"opened", "reopened", "synchronize", "closed"}
    assert pr["concurrency"] == {
        "group": "tba-pr-${{ github.event.number }}",
        "cancel-in-progress": "${{ github.run_attempt == 1 }}",
    }
    assert set(pr["jobs"]) == {"contract-build"}
    call = pr["jobs"]["contract-build"]
    assert call["if"] == "github.event.action != 'closed'"
    assert call["uses"] == "tigrbl/tigrbl_auth/.github/workflows/_contract-build.yml@master"
    assert call["with"]["include-pr-checks"] is True
    assert call["concurrency"]["queue"] == "max"
    assert call["concurrency"]["cancel-in-progress"] is False
    group = call["concurrency"]["group"]
    assert "tba-trusted-validation" in group and "tba-hosted-validation" in group
    assert "github.event.pull_request.head.repo.full_name == github.repository" in group
    assert "github.event.pull_request.user.login" in group and "github.actor" in group
    assert "github.ref" not in group and "github.run_id" not in group


def test_queue_holds_all_parallel_lanes_without_promoting_untrusted_code():
    suite = workflow("_contract-build")
    assert suite["on"]["workflow_call"]["inputs"]["include-pr-checks"]["default"] is False
    jobs = suite["jobs"]
    assert jobs["build-contracts"]["needs"] == "runner-policy"
    assert jobs["quality"]["with"]["run-dependency-review"] is True
    for name in ("quality", "package-python-matrix", "package-node-matrix", "readme-standards"):
        job = jobs[name]
        assert job["if"] == "github.event_name == 'pull_request' && inputs.include-pr-checks"
        assert "needs" not in job and "concurrency" not in job
        assert job["uses"].startswith("tigrbl/tigrbl_auth/.github/workflows/")
        assert job["uses"].endswith("@master")
        assert set(job["permissions"].values()) == {"read"}
        policy = workflow(job["uses"].split("/")[-1].split(".yml")[0])["jobs"]["runner-policy"]
        assert policy["runs-on"]["group"] == "tba-trusted"
        assert "collaborators/" in policy["steps"][0]["run"]
    assert workflow("package-python-matrix")["jobs"]["isolated-package-tests"]["strategy"]["max-parallel"] == 10


def test_master_packages_share_admission_but_certification_and_releases_do_not():
    master = workflow("trusted-package-python")
    assert master["on"] == {"push": {"branches": ["master"]}}
    assert master["concurrency"]["group"] == "tba-master-packages"
    assert master["concurrency"]["cancel-in-progress"] == "${{ github.run_attempt == 1 }}"
    assert master["jobs"]["packages"]["concurrency"] == {
        "group": "tba-trusted-validation", "queue": "max", "cancel-in-progress": False,
    }
    suite = workflow("_master-packages")
    assert set(suite["jobs"]) == {"package-python-matrix", "package-node-matrix", "readme-standards"}
    for name, job in suite["jobs"].items():
        assert job["uses"] == f"./.github/workflows/{name}.yml"
        assert "master" not in workflow(name)["on"].get("push", {}).get("branches", [])
        permissions = job.get("permissions", suite["permissions"])
        assert (permissions.get("id-token") == "write") == (name == "package-python-matrix")
    for name in ("master", "release", "release-candidate"):
        assert workflow(name)["concurrency"]["group"] != "tba-trusted-validation"
