# 0002. A release is a version tag on master, built and rolled out on the machine that runs it

**Status:** Accepted — 2026-11-08. `make rollback` on a deployed machine is removed by ADR 0016.

## Context

Production (ADR 0001) runs from its own checkout on the operator's Mac. That
checkout needs a definite answer to "what should run here", and a way to change
it that cannot catch a half-edited tree.

career-polaris answers this with a version tag. CI builds multi-platform images
from it and pushes them to a registry, a `release.env` pins them by digest, and
a launchd agent rolls the Latest release out (its ADRs 0055, 0060 and 0081).

This repository has no CI, one deployed machine, and that machine builds
natively for its own architecture.

## Decision

- **A release is a version tag.** It is `vMAJOR.MINOR.PATCH` on a commit
  already on `origin/master`.
  - `make release BUMP=patch|minor|major` (`scripts/tag-release.sh`) picks the
    next number, asks, then tags and pushes.
  - It is idempotent: a released `master` is a no-op, and a tag made but not
    pushed is pushed.
- **`make roll-out [TAG=vX.Y.Z]` in production's checkout deploys a release**
  (`scripts/roll-out.sh`). It picks the newest release on `master`, or `TAG`.
  1. Refuse `local`, and a checkout with local changes.
  2. Do nothing if `.rollout/deployed` already names that version.
  3. Refuse a rollback past a migration: a migration file the running release
     added that the target lacks.
  4. Check out the tag, detached.
  5. While the old release still serves: build the prod images, run
     `check-env`, and run `start-infra`.
  6. Run `stop-app`, then `start-app`, which migrates first and waits until
     every service is healthy.
  7. Record the version in `.rollout/deployed` and append to `.rollout/log`.
- **A rollback is `make roll-out TAG=<older>`,** the same path as rolling
  forward.
- **Both run on the host.** `release` pushes with the operator's own git
  credentials, and `roll-out` checks out the code that defines the stack, then
  stops and starts it.

## Consequences

Easier:

- What production runs is a named ref anyone can check out, and a hotfix has a
  release to branch from.
- Production's checkout is never on a branch tip, so nothing merged reaches it
  until someone releases it.
- A release that cannot build or is missing a setting fails before anything is
  stopped.

Harder:

- **Shipping takes two steps:** `make release`, then `make roll-out` in the
  other checkout. Nothing rolls out on its own.
- **Production builds its own images,** so what runs is not the byte-identical
  artifact anything else tested. The same commit builds the same steps, but
  base images are pinned by tag, not digest.
- **Some downtime on every release:** the few seconds between `stop-app` and
  healthy.
- **A rollback past a migration does not work.** `roll-out` refuses it, and
  such a release is fixed forward. `make rollback` (one alembic downgrade)
  remains for a deliberate manual step.
- **Release history lives in two places:** the tags, and `.rollout/log` on the
  machine.

## Alternatives considered

- **career-polaris's full pipeline** (CI gates, GHCR images by digest, a
  launchd controller). It is more than one machine with no CI needs. It is the
  next step if CI is added, and it reuses this tag and checkout layout
  unchanged.
- **`git pull` on a branch in production's checkout.** Lost: what runs is
  whatever `master` was at the last pull, with no name, and nothing to
  roll back to.
- **Deploy from the development checkout.** Lost: it is the separation ADR 0001
  exists for.
