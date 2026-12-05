# Releasing, and rolling back a release

Production (`compute-m5pro-48gb`) runs a version tag, built on the Mac from its own clone,
`~/repo/production/productivity-system` (ADR 0002). Its database schema only moves forward: there
is no target that rolls it back (ADR 0016).

## Shipping a release

1. In a development checkout, with the change merged to master and CI green:
   `make release BUMP=patch|minor|major`. It tags `origin/master` and pushes the tag; it asks
   first.
2. In production's clone: `make roll-out`. It checks out the newest tag, builds the infra, prod and
   test images, runs `check-env` and starts infra while the old release still serves, then runs
   `stop-app` and `start-app`, which migrates first and waits until healthy.
3. Check: `make ps` shows every service healthy, and `http://<mac>:8088` loads.
   `.rollout/log` records what ran.

## Symptom: the new release fails to start, or misbehaves

1. **Look.** `make logs FOLLOW=no` for every service, or `make logs SERVICE=backend`.
2. **Was there a migration?** Compare the two tags:
   `git diff --name-only <previous> <new> -- backend/alembic/versions`.
3. **No migration: roll back the code.** `make roll-out TAG=<previous>`. It rebuilds and starts the
   previous release.
4. **A migration: fix forward.** `roll-out` refuses to go back past a migration, because the older
   code does not know the newer schema. Fix the defect on master, `make release BUMP=patch`, and
   `make roll-out` again.
5. **The migration lost or damaged data:** stop the app (`make stop-app`) and restore the newest
   dump from before the roll-out ([production-database.md](production-database.md) "Restoring from
   a backup"). Then roll out a release whose migrations match the restored schema.

## Escalation

There is one operator. If the Mac itself is gone, rebuild from a fresh clone, restore from Neon
([production-database.md](production-database.md)), and roll out the newest release.
