"""Options and plugins for the Layer 120 suites."""

import pytest

pytest_plugins = (
    "tba_tests_identity.pytest_plugin",
    "tba_tests_interop_jose.pytest_plugin",
)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--certification-lane",
        choices=[
            "core",
            "integration",
            "conformance",
            "security-negative",
            "interop",
            "extension",
            "all",
        ],
        help="Select the certification lane. Defaults to TBA_AUTH_TEST_LANE or core.",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Audit the installed distribution when License Gate is available."""
    if getattr(config.option, "pylicense_package", "") is None:
        # The scripts-only suite installs the dev group without workspace packages.
        scripts_only = all(
            arg.replace("\\", "/").startswith("scripts/tests/") for arg in config.args
        )
        config.option.pylicense_package = "pytest" if scripts_only else "tba-auth"
