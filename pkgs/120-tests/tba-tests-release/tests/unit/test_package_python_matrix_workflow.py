from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]


def test_package_python_matrix_builds_wheels_with_repo_uv_step() -> None:
    workflow = (ROOT / ".github" / "workflows" / "package-python-matrix.yml").read_text(
        encoding="utf-8"
    )

    assert "build-wheelhouse:" in workflow
    assert "needs: [runner-policy, discover-package-matrix, build-wheelhouse]" in workflow
    assert workflow.count("name: python-wheels-${{ github.sha }}-${{ matrix.python }}") == 2
    assert workflow.count("scripts/package_wheels.py") == 2
    assert ' --batch "$PACKAGE_BATCH"' in workflow
    assert 'max-parallel: 10' in workflow
    assert 'python -m pip' not in workflow
    assert "cobycloud/actions/actions/python-package-build" not in workflow
    for suite in (
        "tba-tests-wimse",
        "tba-tests-spiffe",
        "tba-tests-workload-composition",
        "tba-tests-storage",
        "tba-tests-authorization",
        "tba-tests-workload-credential-conformance",
    ):
        assert f"pkgs/120-tests/{suite}/tests" in workflow
    assert "pkgs/120-tests/tba-testkit-wimse-cred-interop/tests" not in workflow
