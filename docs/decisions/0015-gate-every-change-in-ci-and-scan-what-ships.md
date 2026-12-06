# 0015. CI gates every change through the make targets, and the scan blocks only where a change is responsible

**Status:** Accepted — 2026-12-06. Adds a `ci` machine to ADR 0001's. Its host toolchain and `deps` are replaced by ADR 0016.

## Context

Nothing checked a change before it merged. Lint, typecheck and both test tiers ran only when
someone remembered to run them, and nothing read the dependencies or images for known
vulnerabilities. The prod images were first built, migrated and started on the compute machine,
by `make roll-out`, after the release was already tagged.

career-polaris solved the same problem with one `verify` job that runs its `make` targets in
order, a scan that blocks only where a change is responsible for it, a daily scan of master that
owns new advisories, and Dependabot. This repository follows that shape. Unlike career-polaris, its
tests and code gates still run on the host (ADR 0001's accepted deviation), and its releases are
built on the machine that runs them (ADR 0002), so nothing is pushed from CI.

## Decision

- **Two jobs, side by side, on every pull request, every push to master and every version tag**
  (`.github/workflows/ci.yml`). `checks` runs `build-app`, `lint`, `typecheck` and `test-unit`;
  `integration` runs `build-infra`, `build-app`, `start-infra`, `migrate-up`, `test-integration`,
  `start-app` and `scan`. The suites are CPU-bound and a runner has two cores, so two runners
  halve the wait. Each runs the targets a developer runs, in a developer's order. A step the
  pipeline needs becomes a make target, never a CI-only command.
- **Layers are cached between runs.** `make build-app BUILD_CACHE=gha` keeps each image's layers
  in GitHub Actions' cache (`deploy/ci/compose.build-cache.gha.yaml` for the prod images, flags on
  the test images' builds), so a run rebuilds only what its change touched. Without the variable
  the build is a laptop's. Trivy's database is kept in a named volume between its runs.
- **Gates are make targets.** `lint` checks ruff (lint and format) for backend and mcp-server and
  ESLint and Prettier for the frontend, never applying a fix. `typecheck` runs mypy on both Python
  projects and `tsc` on the frontend. `deps` installs exactly what the lockfiles pin.
- **The host runs the tools, at locked versions.** CI installs uv (pinned in the workflow) and
  Node 22, as a laptop does; Python 3.13 matches the images. Each tool's version comes from
  `uv.lock` or `package-lock.json`.
- **A `ci` machine** (`deploy/ci/`): the prod images, nothing mounted, nothing published, its own
  throwaway Postgres, names ending in `-ci` and images tagged `:ci`, so a `ci` checkout on the
  compute machine never replaces the `:prod` images production starts from. `.github/workflows/ci-env.sh` writes `ci` to
  `.machine` and builds `.env` from `.env.example` with random secrets, failing on any required
  name it gives no value. A release that would not build, migrate or boot fails in CI before it
  reaches the compute machine.
- **`make scan` reads what ships.** pip-audit reads each uv project's runtime lockfile set
  (`uv export --no-dev`, hashed; `scripts/audit-python.sh`), npm audit runs with `--omit=dev`, and
  Trivy scans the backend, frontend and mcp-server prod images whole, HIGH and CRITICAL with a fix.
  Trivy and pip-audit versions are pinned in the Makefile. It always exits non-zero on a finding.
- **The scan blocks a version tag and a change to what it reads**: a lockfile, a manifest, a
  Dockerfile, the Makefile, the audit script, an exception file, or the scan's own workflow and
  gate, compared with the first parent (`.github/workflows/scan-gate.sh`). Otherwise a finding is a
  warning on the run, not a red check.
- **A daily scan of master owns new advisories** (`.github/workflows/scan.yml`). A failure opens
  one issue, "Vulnerability scan failing on master", or comments on the open one; a clean run
  closes it.
- **Exceptions are time-boxed.** A finding nobody can fix yet goes in `.trivyignore.yaml` or
  `<project>/pip-audit-ignore.txt`, with a reason and an expiry at most 30 days on; an expired one
  blocks again. npm audit has none; a transitive fix is forced with `overrides`.
- **Dependabot** (`.github/dependabot.yml`) proposes weekly grouped minor and patch bumps for npm,
  uv, the Dockerfiles' base images, the compose infra images and the workflows' actions, each
  waiting a week after release. Python, Node and Postgres majors move only on purpose, and so does
  tunnel-client, which has its own upgrade steps.

## Consequences

Easier:

- A pull request shows whether it passes every gate the release will need, and the prod images
  are built, migrated and started before the compute machine ever sees them.
- A new advisory turns one issue red, not every open pull request; a dependency change still
  cannot bring a known vulnerability in unnoticed.
- Dependencies move in small weekly batches instead of all at once when something breaks.

Harder:

- **A green run is not yet a merge requirement.** The repository is private on a plan without
  branch protection, so a red run warns but does not stop a merge. `make roll-out` does not
  read CI's result either: a version tag's red scan is a signal to fix and tag again, not a lock.
- **Master can hold a known vulnerability between releases.** The daily issue says so.
- **The host toolchain is a second source of versions.** uv and Node are pinned in the workflows
  and must be bumped there by hand, alongside the images' own; moving the gates into containers
  would remove that, and remains the separate change ADR 0001 names.
- **The scanned paths are listed by hand** in `scan-gate.sh`. A new Dockerfile or manifest must be
  added there, or changes to it are only advised on.
- **Every run builds the prod images** and starts them, and both jobs build the images they
  need. A change to a lockfile or a base image misses the cache and pays the full build in both.
- **The Actions cache holds 10 GB per repository** and evicts the oldest entries beyond it; the
  cache scopes are written by hand, one per image.

## Alternatives considered

- **Move every gate into containers first, as career-polaris does.** The same images everywhere and
  no toolchain on the runner, but it needs test image stages for three projects and integration
  tests against compose Postgres instead of testcontainers. Left for its own change.
- **Only lint and tests, no scan or Dependabot.** Smaller, but nothing would read the
  dependencies, and a release could ship a known, fixable vulnerability.
- **Keep the scan blocking on every pull request.** It fails changes for advisories they did not
  cause, and every open pull request pays for one.
