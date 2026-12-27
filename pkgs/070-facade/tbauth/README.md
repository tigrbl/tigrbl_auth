# tbauth

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/tigrbl/tigrbl_auth"><img src="https://raw.githubusercontent.com/tigrbl/tigrbl_auth/master/docs/assets/tba-brand.png" alt="TBA · Tigrbl Auth" width="300"></a></p>
<p align="center"><strong>tbauth</strong></p>
<p align="center">Reserved planning facade for the TBA package suite.</p>
<p align="center">
<a href="https://pypi.org/project/tbauth/"><img alt="pypi: tbauth" src="https://img.shields.io/pypi/v/tbauth?labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml"><img alt="Source version: 0.1.1.dev2" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.1.1.dev2&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml"><img alt="Python: &gt;=3.11,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.11%2C%3C3.16&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml"><img alt="Layer: 070-facade" src="https://img.shields.io/static/v1?label=Layer&amp;message=070-facade&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/README.md#lifecycle-and-migration"><img alt="Lifecycle: planning" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=planning&amp;labelColor=292421&amp;color=245D8C"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=292421&amp;color=994525"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/tbauth/"><img alt="Monthly PyPI downloads: tbauth" src="https://img.shields.io/pypi/dm/tbauth?labelColor=292421&amp;color=08704E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/README.md"><img alt="README hits: tbauth" src="https://hits.sh/github.com/tigrbl/tigrbl_auth/pkgs/070-facade/tbauth/README.md.svg?label=README%20hits&amp;labelColor=292421&amp;color=08704E"></a>
</p>
<p align="center">
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/docs/readme/test_examples.py"><img alt="Tests: example source" src="https://img.shields.io/static/v1?label=Tests&amp;message=example%20source&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/README.md#certification-status"><img alt="Certification: not certified" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20certified&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/blob/master/tools/readme/POLICY.md"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml"><img alt="Evidence: source and CI" src="https://img.shields.io/static/v1?label=Evidence&amp;message=source%20and%20CI&amp;labelColor=292421&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

`tbauth` reserves a short facade name for the TBA package suite while
its public contract is being planned.

This initial release intentionally provides no runtime API and installs no
TBA implementation dependencies. Do not build production integrations
against the placeholder module yet.

- Package: `tbauth`
- Layer: `070-facade`
- Responsibility: Reserved planning facade for the TBA package suite.
- Public surface: [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py).
- Distribution: Python package on PyPI.

### Why This Package

`tbauth` isolates this responsibility: Reserved planning facade for the TBA package suite. Its [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) exposes `__version__`, allowing consumers to select this package without treating adjacent packages as part of its public contract.

### When to Use

Choose `tbauth` for this responsibility: Reserved planning facade for the TBA package suite. Its `070-facade` placement keeps curated public entry points separate from moving implementation ownership out of focused packages.

### Features

- Public source surface: `__version__`.
- Declared responsibility: Reserved planning facade for the TBA package suite.
- Versioned package metadata and maintained checkout examples.

### Non-Goals

`tbauth` does not take ownership of moving implementation ownership out of focused packages.

Its exports and dependency declarations describe its integration surface; they do not establish deployment readiness, protocol certification, or an implicit production configuration.

---

## Getting Started

### Prerequisites

Python `>=3.11,<3.16` is required. The [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml) declares no direct runtime dependencies. Read the example’s inputs and service requirements before execution.

### Installation

```bash
uv add tbauth
```

Install the current `tbauth` source checkout when working ahead of a PyPI release:

```bash
uv pip install ./pkgs/070-facade/tbauth
```

#### Install with uv

<!-- readme-standards:begin installation.uv -->
```bash
uv add tbauth
```
<!-- readme-standards:end installation.uv -->

#### Install with pip

<!-- readme-standards:begin installation.pip -->
```bash
python -m pip install tbauth
```
<!-- readme-standards:end installation.pip -->

#### Install with Poetry

<!-- readme-standards:begin installation.poetry -->
```bash
poetry add tbauth
```
<!-- readme-standards:end installation.poetry -->

### Quick Start

With [uv](https://docs.astral.sh/uv/) available, save the example as `quickstart.py`. This isolated Python 3.12 command requires the selected version to be available on PyPI; Installation also documents the checkout workflow.


```bash
uv run --isolated --no-project --python 3.12 --with "tbauth==0.1.1.dev2" python quickstart.py
```

The placeholder reports the installed distribution version `0.1.0`.

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [docs/readme/quick_start.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/docs/readme/quick_start.py).

```python
from tbauth import __version__

assert __version__ == "0.1.0"
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The example demonstrates the documented `tbauth` source boundary or workflow. Complete its required configuration first. README CI checks the maintained source’s syntax and declarations; it does not claim that external services or the application workflow were exercised.

---

## Usage

### Common Workflows

<!-- readme-standards:begin example.usage -->
Source: [docs/readme/usage.py](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/docs/readme/usage.py).

```python
from tbauth import __version__

assert __version__ == "0.1.0"
```
<!-- readme-standards:end example.usage -->

The following public-entry-point example belongs to `tbauth`. Reserved planning facade for the TBA package suite. Review its explicit collaborators and boundary below before composing it into a service.

### Configuration

Configure `tbauth` through the APIs in [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py); its [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml) describes installation requirements, not an implicit service configuration. No additional package-global configuration contract is inferred from dependencies.

### Error Handling

The inspected `tbauth` source does not establish a package-wide exception hierarchy. Preserve errors from its declared dependencies and validate inputs using the specific public contract in [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py).

### Best Practices

Use the explicit `tbauth` imports documented below and keep collaborator configuration with the caller. Run the package’s relevant tests after changing `__version__`; an import or successful installation alone does not establish its runtime guarantees.

---

## Package Boundary

### What It Owns

`tbauth` belongs to `070-facade` and owns curated public entry points: Reserved planning facade for the TBA package suite.

Its implementation surface is the [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py). Public exports include `__version__`.

Keep moving implementation ownership out of focused packages in their owning packages. The [package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml) records layer placement and local dependency edges.

### Public API and Import Surfaces

Import namespace: `tbauth`.

Source-declared exports or types: `__version__`.

Inspect [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) for exact signatures; this inventory does not designate every internal module as stable.

### Entry Points

<!-- readme-standards:begin entry-points -->
This package declares no command-line, GUI, or plugin entry points in its manifest.
<!-- readme-standards:end entry-points -->

### Injected Dependencies

The [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) for `tbauth` does not declare an explicit service-constructor or keyword-only factory hook in the inspected source. Follow the public types and examples rather than assuming a provider is selected for you.

Manifest dependencies are installation requirements; they do not by themselves establish a runtime dependency-injection contract.

### Protocol Consumers

No direct package-manifest dependency on `tbauth` was found in the audited three-repository inventory. External consumers may still use its documented imports or commands.

### Extensions

For `tbauth`, use the source-declared public interfaces (`__version__`) when composing or extending behavior. Its entry-point section below is authoritative for registered plugins; no additional extension loader is inferred from the package name.

---

## Operations and Readiness

### Operational Requirements

`tbauth` exposes curated public entry points. Inspect the [public entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) for the exported types and composition surface.

A successful import or build is a smoke check, not a production-readiness assertion. Validate the package's behavior and required collaborators with the checks in Verification before promotion.

### Health and Observability

This README does not establish a standalone health endpoint for `tbauth`. Observe the concrete caller’s results, exceptions, and existing test reports. An application that embeds this package must define its own health and telemetry contract.

### Security and Resource Limits

Apply the input, credential, and resource constraints implemented in [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py). The `tbauth` README gate is a documentation check, not a security review or a substitute for the implementation’s limits and caller authorization.

### Compatibility

This source version of `tbauth` declares Python `>=3.11,<3.16`. Consult its dependency constraints before upgrading. Source-version and registry-version badges have separate meanings; this migration makes no additional platform or interoperability certification claim.

---

## Verification

### Tests

A prior published-version quick start informed this example. A registry badge is not evidence that this checkout's selected version or example has been verified against PyPI. See the [public package entry point](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py).

### Certification Status

No external certification is asserted for `tbauth` by this documentation migration. README conformance, example syntax, runtime tests, and protocol or security certification are distinct evidence scopes.

### Evidence

The [README standards CI](https://github.com/tigrbl/tigrbl_auth/actions/workflows/readme-standards.yml) records mechanical documentation results for its tested commit. The [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) and example sources support the package-boundary description; external runtime behavior requires its own test evidence.

---

## FAQ

### Why

**Why select this package?** `tbauth` provides reserved planning facade for the TBA package suite; use its own API boundary rather than assuming neighboring packages are bundled or configured automatically.

### How

**How do I start?** Install or synchronize the environment under Getting Started, follow the maintained example for `tbauth`, and consult [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py) for the exact types and signatures involved.

### When

**When should I validate an upgrade?** Recheck `tbauth` whenever its source version, declared collaborators, configuration, or caller changes. Run relevant behavioral tests in addition to the README gate before promotion.

---

## Documentation and Related Packages

### More Documentation

The [repository contribution guide](https://github.com/tigrbl/tigrbl_auth/blob/master/CONTRIBUTING.md), [package source](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/src/tbauth/__init__.py), and [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml) provide the supporting context for `tbauth`. The [README policy](https://github.com/groupsum/readme-standards/blob/master/docs/outline.md) defines the common document structure.

### Related Packages

`tbauth` declares no local runtime dependency and has no direct consumer in the active manifest graph. Browse the [070-facade layer](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/070-facade) for adjacent package responsibilities; adjacency does not imply a dependency.

### Project Links

<!-- readme-standards:begin project-links -->
- [Documentation](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/070-facade/tbauth#readme)
- [Homepage](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/070-facade/tbauth#readme)
- [Issues](https://github.com/tigrbl/tigrbl_auth/issues)
- [PyPI](https://pypi.org/project/tbauth/)
- [Repository](https://github.com/tigrbl/tigrbl_auth)
- [Source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/070-facade/tbauth)
- [pypi: tbauth](https://pypi.org/project/tbauth/)
<!-- readme-standards:end project-links -->

- [TBA repository](https://github.com/tigrbl/tigrbl_auth)
- [PyPI project](https://pypi.org/project/tbauth/)

- [Package source](https://github.com/tigrbl/tigrbl_auth/tree/master/pkgs/070-facade/tbauth)
- [Package manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml)
- [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/LICENSE) and [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/NOTICE)
- [Report an issue](https://github.com/tigrbl/tigrbl_auth/issues)
- [Package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml)
- [Canonical SSOT registry](https://github.com/tigrbl/tigrbl_auth/blob/master/.ssot/registry.json)
- [PyPI project](https://pypi.org/project/tbauth/)

---

## Contributing

### How to Contribute

Follow the [contribution guide](https://github.com/tigrbl/tigrbl_auth/blob/master/CONTRIBUTING.md) and include a focused example or regression for changes to `tbauth`. Keep package behavior, its documented boundary, and its tests aligned.

### Development Setup

Work from the `pkgs/070-facade/tbauth` checkout. Synchronize its declared development environment with uv, then run the relevant package tests and `python -m pytest docs/readme/test_examples.py`. The repository’s dedicated README job installs `readme-standards==0.2.0` without resolving unrelated runtime packages.

### Notes for Maintainers

Edit authored prose directly in this `tbauth` README. Update source examples in `docs/readme/`, then run `readme-standards render --root . --write` from the package directory and review the diff. Required headings and generated blocks come from package-guide-v1.

---

## Governance

### Ownership and Decision Making

Changes to `tbauth` follow the maintainer review process of [tigrbl/tigrbl_auth](https://github.com/tigrbl/tigrbl_auth) and its contribution guide. Author attribution remains in the [manifest](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/pyproject.toml); this README does not assign new publishing or administrative authority.

### Standards and Policies

`tbauth` follows the [canonical SSOT registry](https://github.com/tigrbl/tigrbl_auth/blob/master/.ssot/registry.json) and [package index](https://github.com/tigrbl/tigrbl_auth/blob/master/index.toml). Keep its `070-facade` ownership, public imports, declared dependencies, examples, and release metadata aligned.

Changes must pass the [README standards gate](https://github.com/tigrbl/tigrbl_auth/blob/master/.github/workflows/readme-standards.yml), package checks, and the evidence requirements relevant to the changed behavior. Update SSOT through the repository's CLI workflow when changing governed claims or boundaries.

### Lifecycle and Migration

The `tbauth` source version is `0.1.1.dev2`. This change standardizes documentation and adds a development-only gate; it does not publish a new runtime version or declare a previously unpublished package released. Preserve explicit deprecation and replacement instructions where present.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/LICENSE).
<!-- readme-standards:end license -->

### Notices

<!-- readme-standards:begin notices -->
See [NOTICE](https://github.com/tigrbl/tigrbl_auth/blob/master/pkgs/070-facade/tbauth/NOTICE) for attribution.
<!-- readme-standards:end notices -->
