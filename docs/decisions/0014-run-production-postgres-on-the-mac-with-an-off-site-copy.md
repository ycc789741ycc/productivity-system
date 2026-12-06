# 0014. Production's Postgres runs on the Mac beside the app; Neon keeps an hourly off-site copy

**Status:** Accepted — 2026-12-05. Replaces ADR 0001's "`compute-m5pro-48gb` runs no infra: its
database is hosted". `make rollback` on this machine is removed by ADR 0016.

## Context

Production's app runs on the operator's Mac (ADR 0001). Its database was hosted on Neon, so every
query crossed the internet, and a page that runs several queries in a row paid that round trip
several times. Neon also suspends an idle compute, so the first request after a quiet spell waited
for it to start.

The app has one user and one machine, so a Postgres container on the same Docker network removes
that latency. Moving it makes the Mac's disk the only live copy, though, so the data needs to leave
the machine regularly. Neon is already paid for and holds the data, and as a target it costs almost
nothing while it sleeps between copies.

## Decision

- **The compute machine runs its own Postgres.** `deploy/compute-m5pro-48gb/compose.infra.yaml`
  runs the shared `postgres` service in a named volume, with no published port. `DATABASE_URL`
  points at `postgres:5432`.
- **A `db-backup` service copies it off-site every hour** (`db-backup/`). Each pass:
  1. `pg_dump`s the database to its own volume, keeping the newest 48 dumps (two days);
  2. when `REPLICA_DATABASE_URL` is set, `pg_restore --clean --single-transaction`s the dump into
     that database. A failed load leaves the previous copy whole, and because each load drops and
     recreates the tables, the copy follows migrations without being migrated itself.
  `make backup` runs one pass on demand. The container turns unhealthy when its last successful
  pass is older than two intervals.
- **The replica is Neon**, the database production used before. It holds nothing else, because
  every pass replaces it.
- **Infra can now hold a built image.** `build-infra` pulls published images and builds the rest.
  `start-infra` never builds, so `roll-out` runs `build-infra` too (amending ADR 0002's step 5).
- **The move itself** is a one-time dump of Neon restored locally while the app is stopped
  (`docs/runbooks/production-database.md`).

## Consequences

Easier:

- Queries stay on the machine, so they take well under a millisecond, and nothing waits for Neon to
  wake up.
- Neon runs only during a pass. Hourly passes use about 18 CU-hours a month on the smallest
  compute, within the Free plan.
- There are two kinds of backup: dumps on the Mac for "undo the last hour", and Neon for "the Mac is
  gone".

Harder:

- **The Mac is the source of truth.** If its disk dies, up to an hour of writes is lost.
- **The data volume is now production data.** `docker volume rm` destroys it, and
  `make clean-up-infra` stays refused on this machine. `make rollback` changes the local database,
  and the next pass copies that change to Neon.
- **A pass replaces Neon wholesale.** A table a migration drops stays behind on Neon until it is
  removed by hand, because `--clean` drops only what the dump contains. A mistake reaches Neon
  within the hour too: an older copy comes from a local dump or from Neon's own restore window.
- **Postgres versions must match.** The Postgres image's major version is pinned twice, in the
  base `postgres` service and in `db-backup/Dockerfile`, and must not be older than the replica's
  server.
- **The local dumps share the disk** with the database they back up.

## Alternatives considered

- **Logical replication to Neon.** The copy would be seconds behind, but Neon would have to connect
  to the Mac, which needs an inbound port. Schema changes aren't replicated, so every migration
  would have to run on both sides. Neon's compute could never suspend, which costs about $19 a month
  and exceeds the Free plan. That is too much for one user's data.
- **Keep Neon as the primary and tune queries.** That would cut the number of round trips, not
  their cost, and would leave the wake-up delay.
- **Dumps to object storage only.** It works too, and it remains the fallback if Neon goes away.
  But it needs a new account and credentials, while Neon already holds this data.
