# tba-access

Deprecated. Use identity administration for tenant membership and policy administration for grants. Existing installations should reconcile legacy data before switching authority.

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/tigrbl/tigrbl_auth"><img src="https://raw.githubusercontent.com/tigrbl/tigrbl_auth/master/docs/assets/tba-brand.png" alt="TBA · Tigrbl Auth" width="300"></a></p>
<p align="center"><strong>tba-access</strong></p>
<p align="center">Deprecated embedded access authority retained for migration</p>
<p align="center">
<a href="https://pypi.org/project/tba-access/"><img alt="pypi: tba-access unpublished" src="https://img.shields.io/static/v1?label=pypi&amp;message=tba-access%20unpublished&amp;labelColor=1E293B&amp;color=92400E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml"><img alt="Source version: 0.1.0.dev1" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.1.0.dev1&amp;labelColor=1E293B&amp;color=4338CA"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml"><img alt="Python: &gt;=3.11,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.11%2C%3C3.16&amp;labelColor=1E293B&amp;color=0F766E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml"><img alt="Layer: 990-deprecated-unpublished" src="https://img.shields.io/static/v1?label=Layer&amp;message=990-deprecated-unpublished&amp;labelColor=1E293B&amp;color=6D28D9"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/README.md#lifecycle-and-migration"><img alt="Lifecycle: active" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=active&amp;labelColor=1E293B&amp;color=166534"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=1E293B&amp;color=86198F"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=1E293B&amp;color=86198F"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/tba-access/"><img alt="pypi downloads: tba-access: unpublished" src="https://img.shields.io/static/v1?label=pypi%20downloads&amp;message=tba-access%3A%20unpublished&amp;labelColor=1E293B&amp;color=92400E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/README.md"><img alt="README hits: tba-access" src="https://hits.sh/github.com/tigrbl/tigrbl_auth/pkgs/990-deprecated-unpublished/tba-access/README.md.svg?label=README%20hits&amp;labelColor=1E293B&amp;color=0E7490"></a>
</p>
<p align="center">
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=1E293B&amp;color=1D4ED8"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/docs/readme/test_examples.py"><img alt="Tests: example source" src="https://img.shields.io/static/v1?label=Tests&amp;message=example%20source&amp;labelColor=1E293B&amp;color=0F766E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/README.md#certification-status"><img alt="Certification: not certified" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20certified&amp;labelColor=1E293B&amp;color=92400E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/tools/readme/POLICY.md"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=1E293B&amp;color=4338CA"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="Evidence: source and CI" src="https://img.shields.io/static/v1?label=Evidence&amp;message=source%20and%20CI&amp;labelColor=1E293B&amp;color=6D28D9"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

Check an authenticated application's permissions before reading or changing scoped resources.

- Package: `tba-access`
- Layer: `990-deprecated-unpublished`
- Responsibility: Deprecated embedded access authority retained for migration
- Public surface: [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py).
- Distribution: Python package in the TBA workspace.

### Why This Package

Applications supply a verified actor and a platform-scoped storage adapter. AccessAuthority checks ownership, audience, profile and permission before dispatch.

### When to Use

Use this runtime when an application owns its storage and needs tenant and account access checks without an additional network service.

### Features

- `AccessAuthority`: declared in src/tba_access/__init__.py

### Non-Goals

- No HTTP or protocol wire schemas.
- No direct layer-01 table access.
- No hidden mutable persistence or provider selection.

---

## Getting Started

### Prerequisites

Python 3.11 through 3.15 is supported. The package has no external Python runtime dependencies. Install from a checkout until a distribution is published.

### Installation

Install from the repository root with the following command.

```bash
uv pip install ./pkgs/990-deprecated-unpublished/tba-access
```

#### uv

<!-- readme-standards:begin installation.uv -->
`tba-access` is not declared published. From the source checkout:

```bash
uv pip install .
```
<!-- readme-standards:end installation.uv -->

#### pip

<!-- readme-standards:begin installation.pip -->
`tba-access` is not declared published. From the source checkout:

```bash
python -m pip install .
```
<!-- readme-standards:end installation.pip -->

#### Poetry

<!-- readme-standards:begin installation.poetry -->
`tba-access` is not declared published. From a separate Poetry project, replace the path with your checkout:

```bash
poetry add /path/to/tba-access
```
<!-- readme-standards:end installation.poetry -->

### Quick Start

From the package directory, run the quick start after installing the local wheel.


```bash
python docs/readme/quick_start.py
```

The example prints `personal` after validating the platform binding.

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [docs/readme/quick_start.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/docs/readme/quick_start.py).

```python
from types import SimpleNamespace
from tba_access import AccessAuthority

storage = SimpleNamespace(platform="example")
access = AccessAuthority(storage=storage, profile="personal", platform="example")
print(access.profile)
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The example demonstrates the documented `tba-access` source boundary or workflow. Complete its required configuration first. README CI checks the maintained source’s syntax and declarations; it does not claim that external services or the application workflow were exercised.

---

## Usage

### Common Workflows

<!-- readme-standards:begin example.usage -->
Source: [docs/readme/usage.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/docs/readme/usage.py).

```python
import asyncio
from types import SimpleNamespace
from tba_access import AccessAuthority

async def main():
    storage = SimpleNamespace(platform="example")
    port = AccessAuthority(storage=storage, profile="global", platform="example")
    actor = SimpleNamespace(platform_id="example", principal_id="person", account_id="acct",
                            audience="customers", permissions=frozenset())
    resource = SimpleNamespace(platform="example", kind="agents", scope="other", subject="")
    try:
        await port.execute(actor, resource, "list")
    except PermissionError:
        print("Cross-account access denied")
    else:
        raise AssertionError("Expected denial before storage access")

asyncio.run(main())
```
<!-- readme-standards:end example.usage -->

The usage example prints `Cross-account access denied`. It exercises denial before database access.

### Configuration

Configure `tba-access` through the APIs in [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py); its [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml) describes installation requirements, not an implicit service configuration. No additional package-global configuration contract is inferred from dependencies.

### Error Handling

The inspected `tba-access` source raises `TenantAdministrationNotFoundError`, `TenantAdministrationPolicyError`, `TenantAdministrationValidationError`, `TypeError`. Handle these at the calling boundary and consult the implementation for the triggering conditions.

### Best Practices

Use the explicit `tba-access` imports documented below and keep collaborator configuration with the caller. Run the package’s relevant tests after changing `AccessAuthority`; an import or successful installation alone does not establish its runtime guarantees.

---

## Package Boundary

### What It Owns

The runtime checks current membership and permission, applies allowed state transitions and asks the host to persist changes against the previous revision.

Its implementation surface is the [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py).

Keep HTTP wire schemas, direct table ownership, or hidden provider selection in their owning packages. The [package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml) records layer placement and local dependency edges.

### Public API and Import Surfaces

Import namespace: `tba_access`.

Source-declared exports or types: `AccessAuthority`.

Inspect [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py) for exact signatures; this inventory does not designate every internal module as stable.

### Entry Points

<!-- readme-standards:begin entry-points -->
This package declares no command-line, GUI, or plugin entry points in its manifest.
<!-- readme-standards:end entry-points -->

### Injected Dependencies

Supply a storage adapter for the platform with require_current, membership, update_member, rows, get, save and sessions methods. The adapter must reject stale revisions and isolate each workspace.

### Protocol Consumers

- Protocol-neutral; layer-50 packages may bind these operations.

### Extensions

For `tba-access`, use the source-declared public interfaces (`AccessAuthority`) when composing or extending behavior. Its entry-point section below is authoritative for registered plugins; no additional extension loader is inferred from the package name.

---

## Operations and Readiness

### Operational Requirements

The host must supply current authenticated membership, scoped reads, session operations and durable writes with optimistic concurrency checks.

### Health and Observability

This README does not establish a standalone health endpoint for `tba-access`. Observe the concrete caller’s results, exceptions, and existing test reports. An application that embeds this package must define its own health and telemetry contract.

### Security and Resource Limits

Apply the input, credential, and resource constraints implemented in [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py). The `tba-access` README gate is a documentation check, not a security review or a substitute for the implementation’s limits and caller authorization.

### Compatibility

This source version of `tba-access` declares Python `>=3.11,<3.16`. Consult its dependency constraints before upgrading. Source-version and registry-version badges have separate meanings; this migration makes no additional platform or interoperability certification claim.

---

## Verification

### Tests

A prior published-version quick start informed this example. A registry badge is not evidence that this checkout's selected version or example has been verified against PyPI. See the [public package entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py).

### Certification Status

No external certification is asserted for `tba-access` by this documentation migration. README conformance, example syntax, runtime tests, and protocol or security certification are distinct evidence scopes.

### Evidence

The [README standards CI](https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml) records mechanical documentation results for its tested commit. The [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py) and example sources support the package-boundary description; external runtime behavior requires its own test evidence.

---

## FAQ

### Why

**Why select this package?** It lets an application keep one authority for resource permissions across multiple directory and workspace scopes.

### How

Integration step. **How do I start?** Install or synchronize the environment under Getting Started, follow the maintained example for `tba-access`, and consult [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py) for the exact types and signatures involved.

### When

**When should I validate an upgrade?** Recheck `tba-access` whenever its source version, declared collaborators, configuration, or caller changes. Run relevant behavioral tests in addition to the README gate before promotion.

---

## Documentation and Related Packages

### More Documentation

The [repository contribution guide](https://github.com/tigrbl/tigrbl_auth/blob/master/CONTRIBUTING.md), [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/src/tba_access/__init__.py), and [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml) provide the supporting context for `tba-access`. The [README policy](https://github.com/groupsum/readme-standards/blob/master/docs/outline.md) defines the common document structure.

### Related Packages

Declared local runtime dependencies:

- [tba-concrete-capability](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/010-concrete/tba-concrete-capability/README.md)
- [tba-contracts-identity](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/002-contracts/tba-contracts-identity/README.md)

Direct downstream consumers:

- [tba-runtime-identity-administration](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-runtime-identity-administration/README.md)
- [tba-server-identity](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-server-identity/README.md)

### Project Links

<!-- readme-standards:begin project-links -->
- [Documentation](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/990-deprecated-unpublished/tba-access#readme)
- [Homepage](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/990-deprecated-unpublished/tba-access#readme)
- [Issues](https://github.com/tigrbl/tigrbl_auth/issues)
- [PyPI](https://pypi.org/project/tba-access/)
- [Repository](https://github.com/tigrbl/tigrbl_auth)
- [Source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/990-deprecated-unpublished/tba-access)
- [pypi: tba-access](https://pypi.org/project/tba-access/)
<!-- readme-standards:end project-links -->

- [Package source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/990-deprecated-unpublished/tba-access)
- [Package manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml)
- [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/LICENSE) and [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/NOTICE)
- [Report an issue](https://github.com/tigrbl/tigrbl_auth/issues)
- [Package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml)
- [Canonical SSOT registry](https://github.com/tigrbl/tigrbl_auth/blob/master/.ssot/registry.json)
- [PyPI project](https://pypi.org/project/tba-access/)

---

## Contributing

### How to Contribute

Follow the [contribution guide](https://github.com/tigrbl/tigrbl_auth/blob/master/CONTRIBUTING.md) and include a focused example or regression for changes to `tba-access`. Keep package behavior, its documented boundary, and its tests aligned.

### Development Setup

Work from the `pkgs/990-deprecated-unpublished/tba-access` checkout. Synchronize its declared development environment with uv, then run the relevant package tests and `python -m pytest docs/readme/test_examples.py`. The repository’s dedicated README job installs `readme-standards==0.1.3` without resolving unrelated runtime packages.

### Notes for Maintainers

Edit authored prose directly in this `tba-access` README. Update source examples in `docs/readme/`, then run `readme-standards render --root . --write` from the package directory and review the diff. Required headings and generated blocks come from package-guide-v1.

---

## Governance

### Ownership and Decision Making

Changes to `tba-access` follow the maintainer review process of [tigrbl/tigrbl_auth](https://github.com/tigrbl/tigrbl_auth) and its contribution guide. Author attribution remains in the [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/pyproject.toml); this README does not assign new publishing or administrative authority.

### Standards and Policies

`tba-access` follows the [canonical SSOT registry](https://github.com/tigrbl/tigrbl_auth/blob/master/.ssot/registry.json) and [package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml). Keep its `990-deprecated-unpublished` ownership, public imports, declared dependencies, examples, and release metadata aligned.

Changes must pass the [README standards gate](https://github.com/tigrbl/tigrbl_auth/blob/master/.github/workflows/readme-standards.yml), package checks, and the evidence requirements relevant to the changed behavior. Update SSOT through the repository's CLI workflow when changing governed claims or boundaries.

### Lifecycle and Migration

The `tba-access` source version is `0.1.0.dev1`. Check PyPI for available releases before installing this version.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/LICENSE).
<!-- readme-standards:end license -->

### Notices

<!-- readme-standards:begin notices -->
See [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/990-deprecated-unpublished/tba-access/NOTICE) for attribution.
<!-- readme-standards:end notices -->
