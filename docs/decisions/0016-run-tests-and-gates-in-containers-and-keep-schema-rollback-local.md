# 0016. Tests and gates run in containers, migrations roll back only locally, and the make targets take the guideline's names

**Status:** Accepted — 2026-12-06. Replaces ADR 0001's "tests still run on the host" deviation,
ADR 0002's and ADR 0014's `make rollback` on a deployed machine, and ADR 0015's host toolchain.

## Context

The design guideline's `make` contract (`command/targets.md`, `containers.md`, `migrations.md`)
had drifted from this repository's Makefile in five places:

- **Tests and code gates ran on the host** with uv and npm (ADR 0001's accepted deviation, carried
  into CI by ADR 0015). A contributor needed Python, uv and Node at the right versions, and CI
  pinned uv and Node a second time, by hand, beside the images' own.
- **Integration tests started their own Postgres** with testcontainers instead of using the
  running infra, so `test-integration` needed no `start-infra` but did need the Docker socket from
  wherever pytest ran, which a container cannot have without root on the host.
- **`make rollback` ran on every machine**, production included, where it changed the live schema
  and the next backup pass copied the change to Neon (ADR 0014). The guideline keeps a deployed
  schema forward-only: a bad migration is fixed by a new one.
- **Target names differed:** `migrate` and `rollback` for the guideline's `migrate-up` and
  `migrate-down`, `clean-up-infra` for `reset-infra`, and one test target per directory
  (`test-backend-unit`, …) where the guideline narrows a run with a variable.
- **`logs` read only the app,** with no way to narrow it to one service.

ADR 0015 named the move into containers as its own change: test stages for three projects, and
integration tests against compose Postgres.

## Decision

- **Each project's Dockerfile gets a `test` stage**: every dependency, dev ones included, with the
  source and tests baked in. `build-app` builds all three on every machine, tagged
  `productivity-system-{backend,frontend,mcp-server}:<machine tag>-test` (`dev-test`, `ci-test`,
  `prod-test`), so a roll-out on the Mac never replaces the development checkout's test images, as
  ADR 0015 keeps `:ci` apart from `:prod`.
- **Tests and gates run in those images, never on the host and never on a mount.**
  - `test-unit`, `lint` and `typecheck` run with `--network none`.
  - `test-integration` runs the backend suite on this machine's network, given only `.env`'s
    `DATABASE_URL`. It assumes infra is up and migrated, and fails with `make start-infra` when
    it is not. The MCP server's suite serves real HTTP over the container's loopback.
  - Missing test images fail with `make build-app`. No test or gate target builds or starts
    anything.
- **The backend's integration suite works in a database of its own**: it creates
  `<db>_it_<random>` on the running Postgres, migrates it, and drops it when the run ends, so the
  developer's data is never read or truncated. Run by hand without `DATABASE_URL`, it still
  starts its own Postgres with testcontainers.
- **`make scan`'s audits run in the test images too.** `scripts/audit-python.sh` arrives on stdin
  and the ignore file as a variable, so nothing is mounted. `deps` is gone: nothing on the host
  needs installed dependencies. CI needs Docker, make and Python 3 for `ci-env.sh`.
- **Narrowing is a variable:** `PART=backend|frontend|mcp` and `PATTERN=` (pytest `-k`, vitest
  `-t`) on `test-unit`, `test-integration`, `lint` and `typecheck`.
- **The guideline's names:** `migrate-up` (what `start-app` runs first), `migrate-down [STEPS=n]`
  and `reset-infra`. The old names are gone, not aliased.
- **`migrate-down` is local only** (`require-local`) and never a dependency. A deployed machine has
  no schema rollback target: a bad migration is fixed forward with a new release, and lost data
  comes back from a backup (`docs/runbooks/production-database.md`).
- **`logs` reads the app and infra together** (`scripts/logs.sh`), `SERVICE=` narrows it to one
  service in whichever project runs it, `FOLLOW=no` prints and exits, `TAIL=n` bounds the history,
  and it says so, starting nothing, when nothing runs.

## Consequences

Easier:

- A laptop needs Docker and make. The tests, gates and scan run the same images in CI and locally,
  and their tool versions come only from the lockfiles and Dockerfiles.
- An integration run never touches the developer's data and can be repeated without a reset.
- No target can roll production's schema back by mistake.

Harder:

- **Edit, rebuild, test.** The test images bake the source in, so `make build-app` comes before
  `make test-unit` after every edit. Layer caching keeps it short; an IDE's own pytest or vitest
  still works for a quick loop, outside the contract.
- **`test-integration` needs the stack's infra up and migrated**, where it used to need nothing.
- **Every machine builds three more images.** `make roll-out` on the compute machine pays for them
  too.
- **A deployed schema cannot be stepped back.** A broken migration in production means a new
  release or a restore from a dump, not a one-line command.
- **Muscle memory breaks**: `make migrate`, `make rollback`, `make clean-up-infra` and the per-side
  test targets now fail as unknown targets.

## Alternatives considered

- **Keep tests and gates on the host** (ADR 0001 and 0015 as they were). Lost: it leaves two sources
  of tool versions and a host toolchain every contributor must install, which is the guideline's
  first rule for commands.
- **Mount the Docker socket into the test container** so testcontainers keeps working. Lost: it
  hands the test image root on the host, and the infra it would start duplicates the stack's own.
- **Run integration tests in the developer's database and truncate between tests.** Lost: running
  the suite would wipe the developer's local data, which the guideline forbids as a side effect.
- **Keep `make rollback` for production, refused without a confirmation.** Lost: a downgrade on
  production drops what the migration added, and the next backup copies the loss off-site within
  the hour; restoring a dump is the safer undo, and it is already a runbook.
- **Keep the old target names as aliases.** Lost: two names for one target is the parallel
  interface the guideline asks not to grow.
