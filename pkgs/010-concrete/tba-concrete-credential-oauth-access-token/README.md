# tba-concrete-credential-oauth-access-token

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/tigrbl/tigrbl_auth"><img src="https://raw.githubusercontent.com/tigrbl/tigrbl_auth/master/docs/assets/tba-brand.png" alt="TBA · Tigrbl Auth" width="300"></a></p>
<p align="center"><strong>tba-concrete-credential-oauth-access-token</strong></p>
<p align="center">Issuer, resource, scopes, expiry, token type and optional proof binding</p>
<p align="center">
<a href="https://pypi.org/project/tba-concrete-credential-oauth-access-token/"><img alt="pypi: tba-concrete-credential-oauth-access-token unpublished" src="https://img.shields.io/static/v1?label=pypi&amp;message=tba-concrete-credential-oauth-access-token%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/pyproject.toml"><img alt="Source version: 0.1.0" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.1.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/pyproject.toml"><img alt="Python: &gt;=3.11,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.11%2C%3C3.16&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/pyproject.toml"><img alt="Layer: 010-concrete" src="https://img.shields.io/static/v1?label=Layer&amp;message=010-concrete&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/README.md#lifecycle-and-migration"><img alt="Lifecycle: active" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=active&amp;labelColor=292421&amp;color=24654A"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=292421&amp;color=994525"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/tba-concrete-credential-oauth-access-token/"><img alt="pypi downloads: tba-concrete-credential-oauth-access-token: unpublished" src="https://img.shields.io/static/v1?label=pypi%20downloads&amp;message=tba-concrete-credential-oauth-access-token%3A%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/README.md"><img alt="README hits: tba-concrete-credential-oauth-access-token" src="https://hits.sh/github.com/tigrbl/tigrbl_auth/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/README.md.svg?label=README%20hits&amp;labelColor=292421&amp;color=08704E"></a>
</p>
<p align="center">
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/docs/readme/test_examples.py"><img alt="Tests: example source" src="https://img.shields.io/static/v1?label=Tests&amp;message=example%20source&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/README.md#certification-status"><img alt="Certification: not certified" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20certified&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/tools/readme/POLICY.md"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="Evidence: source and CI" src="https://img.shields.io/static/v1?label=Evidence&amp;message=source%20and%20CI&amp;labelColor=292421&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

Issuer, resource, scopes, expiry, token type and optional proof binding. Model bearer as presentation, including opaque static bearer via a generic binding when OAuth does not apply.

### Why This Package

Use `tba-concrete-credential-oauth-access-token` to keep the following behavior independently testable. Reject wrong resource, scope widening and expired or mismatched proof.

### When to Use

Choose this package when integrating the access_token.py surface.

### Features

The example exercises the public tba_concrete_credential_oauth_access_token import. Issuer, resource, scopes, expiry, token type and optional proof binding. Model bearer as presentation, including opaque static bearer via a generic binding when OAuth does not apply.

### Non-Goals

The host owns trusted user interaction, identity policy and persistent state.

---

## Getting Started

### Prerequisites

Use Python 3.11 through 3.15 and install matching workspace dependencies. The examples run locally with synthetic inputs.

### Installation

From the package directory, use `uv pip install .` or `pip install .`.

#### Install with uv

<!-- readme-standards:begin installation.uv -->
`tba-concrete-credential-oauth-access-token` is not declared published. From the source checkout:

```bash
uv pip install .
```
<!-- readme-standards:end installation.uv -->

#### Install with pip

<!-- readme-standards:begin installation.pip -->
`tba-concrete-credential-oauth-access-token` is not declared published. From the source checkout:

```bash
python -m pip install .
```
<!-- readme-standards:end installation.pip -->

#### Install with Poetry

<!-- readme-standards:begin installation.poetry -->
`tba-concrete-credential-oauth-access-token` is not declared published. From a separate Poetry project, replace the path with your checkout:

```bash
poetry add /path/to/tba-concrete-credential-oauth-access-token
```
<!-- readme-standards:end installation.poetry -->

### Quick Start

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [docs/readme/quick_start.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/docs/readme/quick_start.py).

```python
from tba_concrete_credential_oauth_access_token import OAuthAccessTokenCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


item = OAuthAccessTokenCredential(
    binding=binding, issuer="https://issuer.test", client_id="app"
)
item.check(request, current=ref, now=1)
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The example exits successfully without printing credentials. A failed assertion indicates an incompatible installation.

---

## Usage

### Common Workflows

Run `python docs/readme/usage.py` after installation.

<!-- readme-standards:begin example.usage -->
Source: [docs/readme/usage.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/docs/readme/usage.py).

```python
from tba_concrete_credential_oauth_access_token import OAuthAccessTokenCredential
from tba_contracts_credential_use import (
    CredentialBinding,
    CredentialConstraints,
    CredentialRef,
    CredentialTarget,
    CredentialUseRequest,
)

ref = CredentialRef("team", "id", 1)
target = CredentialTarget("team", "https://example.test")
binding = CredentialBinding(ref, target, CredentialConstraints("login", 100))
request = CredentialUseRequest("me", binding, "login")


item = OAuthAccessTokenCredential(
    binding=binding, issuer="https://issuer.test", client_id="app"
)
item.check(request, current=ref, now=1)

assert item.binding.reference == ref
```
<!-- readme-standards:end example.usage -->

### Configuration

Use the explicit inputs in the example. Keep trusted clients and callbacks in the application process.

### Error Handling

Reject wrong resource, scope widening and expired or mismatched proof.

### Best Practices

Recheck the target and revision before use. Treat cancellation and unsupported actions as failures.

---

## Package Boundary

### What It Owns

The implementation is located in `access_token.py`. Changes to this surface belong in `tba-concrete-credential-oauth-access-token`.

### Public API and Import Surfaces

Import from `tba_concrete_credential_oauth_access_token`. See [the package entry point](src/tba_concrete_credential_oauth_access_token/__init__.py).

### Entry Points

<!-- readme-standards:begin entry-points -->
This package declares no command-line, GUI, or plugin entry points in its manifest.
<!-- readme-standards:end entry-points -->

### Injected Dependencies

The [package manifest](pyproject.toml) lists direct dependencies. Supply live integrations from trusted host code.

### Protocol Consumers

Callers should check the operation result before advancing the authentication flow.

### Extensions

Keep vendor-specific data behind the public interface.

---

## Operations and Readiness

### Operational Requirements

Verify the installed build in an isolated environment before enabling it for real accounts.

### Health and Observability

Log outcome categories only. Exclude credential data and session handles.

### Security and Resource Limits

Bound attempts and lifetimes at the authoritative store. Use synthetic data in tests.

### Compatibility

Use a matching build of the workspace packages. This integration is under development.

---

## Verification

### Tests

Run `python -m pytest tests docs/readme` in the development environment.

### Certification Status

No independent certification is claimed.

### Evidence

[Focused tests](tests/unit/test_vault_integration.py) exercise the public behavior.

---

## FAQ

### Why

The package gives applications a single import for the behavior described in [Features](#features).

### How

Start with the [local example](docs/readme/quick_start.py).

### When

Use this integration after the [focused tests](tests/unit/test_vault_integration.py) pass for your installed versions.

---

## Documentation and Related Packages

### More Documentation

See [the executable examples](docs/readme/).

### Related Packages

See [dependency declarations](pyproject.toml).

### Project Links

<!-- readme-standards:begin project-links -->
- [PyPI](https://pypi.org/project/tba-concrete-credential-oauth-access-token/)
- [Source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token)
- [pypi: tba-concrete-credential-oauth-access-token](https://pypi.org/project/tba-concrete-credential-oauth-access-token/)
<!-- readme-standards:end project-links -->

---

## Contributing

### How to Contribute

Include a regression test for each change in observable behavior.

### Development Setup

Use the repository development environment with pytest and Ruff.

### Notes for Maintainers

When the public surface changes, run both README examples against the built wheel and preserve the regression cases.

---

## Governance

### Ownership and Decision Making

The repository maintainers review changes to this package.

### Standards and Policies

Follow the repository package and test conventions.

### Lifecycle and Migration

This is a new package. Existing integrations should retain their current imports until compatibility checks pass.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/LICENSE).
<!-- readme-standards:end license -->

### Notices

<!-- readme-standards:begin notices -->
See [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-credential-oauth-access-token/NOTICE) for attribution.
<!-- readme-standards:end notices -->
