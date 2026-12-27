# GitHub Actions Certification Pipeline

## Workflow topology

- `/.github/workflows/pr.yml` admits the entire PR suite through the reusable contract workflow on master.
- `/.github/workflows/trusted-package-python.yml` admits the master Python, Node and README checks together.
- `/.github/workflows/master.yml` calls reusable quality, contracts, certification-matrix, and evidence lanes for `master`.
- `/.github/workflows/release-candidate.yml` builds release candidates, SBOMs, signed bundles, and GitHub artifact attestations.
- `/.github/workflows/release.yml` is the tag-driven final release orchestrator and publishes only after the reusable certification, evidence, and attestation lanes succeed.
- `/.github/workflows/recertify.yml` runs the reusable certification stack on schedule or on demand, then records recertification state.

## PR and package scheduling

Each PR has its own concurrency group. A new head cancels the old run,
including a run waiting for admission. The new revision joins the back of
the queue. Closing or merging a PR cancels its run without starting another
validation. To replace several PRs with one consolidated change, close the
obsolete PRs explicitly. File overlap never implies supersession. A manual
retry cannot preempt the current revision.

The single call to `_contract-build.yml@master` holds admission until all
five lanes finish or the run is cancelled. The check required by branch
protection remains `contract-build / build-contracts`. The four additional
lanes are opt-in for PRs only. They run in parallel with the contract job
and retain their own runner policies and package isolation.

Same-repository human PRs to master and automatic master package sweeps
share `tba-trusted-validation`. Each newer master push supersedes only the
older package sweep. Bot and fork PRs use `tba-hosted-validation`. Queue
membership never grants access to the trusted runner group. The pinned
workflows still verify the PR head and contributor permissions.

GitHub orders each queue by arrival at the concurrency group and accepts
up to 100 pending entries. Check the Actions run for pending admission
before investigating runner availability. Once admitted, the Python matrix
can use up to ten slots. Master certification, manual package dispatches
and protected releases remain independent and may use available slots.

## Reusable workflows

- `/.github/workflows/_quality.yml`
- `/.github/workflows/_contract-build.yml`
- `/.github/workflows/_master-packages.yml`
- `/.github/workflows/_contracts.yml`
- `/.github/workflows/_certification-matrix.yml`
- `/.github/workflows/_evidence.yml`
- `/.github/workflows/_release-bundle.yml`
- `/.github/workflows/_publish.yml`

## Security and provenance posture

- every workflow defaults to `permissions: contents: read`
- `id-token: write` is limited to Trusted Publishing and attestation jobs
- `attestations: write` is limited to attestation-producing jobs
- Ed25519 repository release-bundle signing remains in place
- GitHub build provenance attestations are emitted for generated contracts, wheels, sdists, SBOMs, and release bundles
- the release-bundle workflow verifies those attestations before promotion
- PyPI publication uses Trusted Publishing via the `pypi` environment and no longer uses a long-lived `PYPI_API_TOKEN`

## Repository settings that must be enabled in GitHub

These controls cannot be enforced from the repository contents alone and must be enabled in repository or organization settings:

- branch protection for `main` and `master`
- required status checks for `pr`, `main`, `release-candidate`, `release`, and `recertify`
- the `pypi` environment with Trusted Publishing configured for this repository

## Current checkpoint truth

This pipeline refactor improves automation and provenance, but it does not by itself make the package certifiably fully featured or certifiably fully RFC/spec compliant. The current authoritative truth remains in:

- `CURRENT_STATE.md`
- `CERTIFICATION_STATUS.md`
- `docs/compliance/current_state_report.md`
- `docs/compliance/certification_state_report.md`
- `docs/compliance/truth_chain.md`
