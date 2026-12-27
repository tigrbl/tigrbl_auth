# tba-durability-platform-administrator

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/tigrbl/tigrbl_auth"><img src="https://raw.githubusercontent.com/tigrbl/tigrbl_auth/master/docs/assets/tba-brand.png" alt="TBA · Tigrbl Auth" width="300"></a></p>
<p align="center"><strong>tba-durability-platform-administrator</strong></p>
<p align="center">Durable administrator enrollment operations</p>
<p align="center">
<a href="https://pypi.org/project/tba-durability-platform-administrator/"><img alt="pypi: tba-durability-platform-administrator unpublished" src="https://img.shields.io/static/v1?label=pypi&amp;message=tba-durability-platform-administrator%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/pyproject.toml"><img alt="Source version: 0.1.0.dev3" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.1.0.dev3&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/pyproject.toml"><img alt="Python: &gt;=3.11,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.11%2C%3C3.16&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/pyproject.toml"><img alt="Layer: 030-storage-runtime" src="https://img.shields.io/static/v1?label=Layer&amp;message=030-storage-runtime&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/README.md#lifecycle-and-migration"><img alt="Lifecycle: active" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=active&amp;labelColor=292421&amp;color=24654A"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=292421&amp;color=994525"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/tba-durability-platform-administrator/"><img alt="pypi downloads: tba-durability-platform-administrator: unpublished" src="https://img.shields.io/static/v1?label=pypi%20downloads&amp;message=tba-durability-platform-administrator%3A%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/README.md"><img alt="README hits: tba-durability-platform-administrator" src="https://hits.sh/github.com/tigrbl/tigrbl_auth/pkgs/030-storage-runtime/tba-durability-platform-administrator/README.md.svg?label=README%20hits&amp;labelColor=292421&amp;color=08704E"></a>
</p>
<p align="center">
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/docs/readme/test_examples.py"><img alt="Tests: example source" src="https://img.shields.io/static/v1?label=Tests&amp;message=example%20source&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/README.md#certification-status"><img alt="Certification: not certified" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20certified&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/tools/readme/POLICY.md"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="Evidence: source and CI" src="https://img.shields.io/static/v1?label=Evidence&amp;message=source%20and%20CI&amp;labelColor=292421&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

Durable administrator enrollment operations.

### Why This Package

Provides the storage-runtime boundary for scoped platform identities in Tigrbl Auth.

### When to Use

Pass the current async session to bind_operations_for_session. A session factory opens a transaction per operation.

### Features

Public entry point `bind_operations_for_session`.

### Non-Goals

The package operates at its declared layer. Each host application supplies its authority and dependencies.

---

## Getting Started

### Prerequisites

Use Python 3.10 through 3.15 and the dependencies in the package manifest.

### Installation

#### Install with uv

<!-- readme-standards:begin installation.uv -->
`tba-durability-platform-administrator` is not declared published. From the source checkout:

```bash
uv pip install .
```
<!-- readme-standards:end installation.uv -->

From a TBA checkout, install the workspace dependencies with `uv sync --locked`.

#### Install with pip

<!-- readme-standards:begin installation.pip -->
`tba-durability-platform-administrator` is not declared published. From the source checkout:

```bash
python -m pip install .
```
<!-- readme-standards:end installation.pip -->

Install from a TBA checkout with `pip install pkgs/030-storage-runtime/tba-durability-platform-administrator` once its dependencies are available.

#### Install with Poetry

<!-- readme-standards:begin installation.poetry -->
`tba-durability-platform-administrator` is not declared published. From a separate Poetry project, replace the path with your checkout:

```bash
poetry add /path/to/tba-durability-platform-administrator
```
<!-- readme-standards:end installation.poetry -->

Use the package manifest to build a wheel and install it with its dependency closure.

### Quick Start

The example resolves the package's public entry point.

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [docs/readme/quick_start.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/docs/readme/quick_start.py).

```python
from tba_durability_platform_administrator import bind_operations_for_session

print(bind_operations_for_session.__class__.__name__)
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The import succeeds and the example prints the entry point's Python object type.

---

## Usage

### Common Workflows

<!-- readme-standards:begin example.usage -->
Source: [docs/readme/usage.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/docs/readme/usage.py).

```python
from tba_durability_platform_administrator import bind_operations_for_session

assert bind_operations_for_session is not None
```
<!-- readme-standards:end example.usage -->

Typical workflow. Pass the current async session to bind_operations_for_session. A session factory opens a transaction per operation.

### Configuration

The package reads its inputs from explicit arguments supplied by the caller.

### Error Handling

Use the identity conflict and authorization errors at the application boundary.

### Best Practices

Pass stable identifiers from the authoritative workspace or platform instance.

---

## Package Boundary

### What It Owns

Durable administrator enrollment operations.

### Public API and Import Surfaces

Import `bind_operations_for_session` from `tba_durability_platform_administrator`.

### Entry Points

<!-- readme-standards:begin entry-points -->
This package declares no command-line, GUI, or plugin entry points in its manifest.
<!-- readme-standards:end entry-points -->

Python API `tba_durability_platform_administrator.bind_operations_for_session`.

### Injected Dependencies

Composition requirement. Pass the current async session to bind_operations_for_session. A session factory opens a transaction per operation.

### Protocol Consumers

TBA identity administration and product integrations use the public Python API.

### Extensions

Use the owning layer's contracts when composing this package into a TBA application.

---

## Operations and Readiness

### Operational Requirements

Deployment requirement. Pass the current async session to bind_operations_for_session. A session factory opens a transaction per operation.

### Health and Observability

Observe identity operations at the hosting application or storage boundary.

### Security and Resource Limits

Authenticate callers and enforce workspace or platform grants before mutations.

### Compatibility

The package is a development release in the TBA workspace.

---

## Verification

### Tests

The repository checks example syntax and exercises the mounted scoped identity routes.

### Certification Status

Source package under development.

### Evidence

[Scoped identity tests](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/120-tests/tba-tests-administration/tests/integration/test_scoped_identity_packages.py).

---

## FAQ

### Why

Use this package when the application needs the storage-runtime boundary for this identity family.

### How

Integration step. Pass the current async session to bind_operations_for_session. A session factory opens a transaction per operation.

### When

Integrate after configuring the identity authority and the application's scoped grants.

---

## Documentation and Related Packages

### More Documentation

[Scoped identity integration](../../../docs/scoped-identity-packages.md).

### Related Packages

`tba-durability-identity`, `tba-storage-platform-administrator`, `tba-concrete-administrator-identity`, `tba-contracts-identity`, `tba-storage-principals`

### Project Links

<!-- readme-standards:begin project-links -->
- [PyPI](https://pypi.org/project/tba-durability-platform-administrator/)
- [Repository](https://github.com/tigrbl/tigrbl_auth)
- [Source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/030-storage-runtime/tba-durability-platform-administrator)
- [pypi: tba-durability-platform-administrator](https://pypi.org/project/tba-durability-platform-administrator/)
<!-- readme-standards:end project-links -->

[Source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/030-storage-runtime/tba-durability-platform-administrator).

---

## Contributing

### How to Contribute

Add lifecycle or boundary proof to the administration test suite for changes to the public behavior.

### Development Setup

Use the root uv workspace and package index.

### Notes for Maintainers

Keep public imports and dependency declarations in sync with the package index.

---

## Governance

### Ownership and Decision Making

Tigrbl Auth maintains this package.

### Standards and Policies

[Repository README policy](../../../tools/readme/POLICY.md).

### Lifecycle and Migration

Install the applicable storage migrations before enabling the corresponding administration routes.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/LICENSE).
<!-- readme-standards:end license -->

Apache-2.0.

### Notices

<!-- readme-standards:begin notices -->
See [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/030-storage-runtime/tba-durability-platform-administrator/NOTICE) for attribution.
<!-- readme-standards:end notices -->

[NOTICE](NOTICE).
