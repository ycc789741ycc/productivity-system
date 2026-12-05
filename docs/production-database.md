# Production's database

Production (`compute-m5pro-48gb`) runs its own Postgres beside the app, and `db-backup` copies it
every hour to a local volume and to Neon. ADR 0014 explains why. Every command below runs in
production's clone, `~/repo/production/productivity-system`, unless it says otherwise.

```text
backend ──► postgres:5432 ──► db-backup ──► /backups volume (newest 48 dumps)
                                      └───► Neon (REPLICA_DATABASE_URL), replaced each pass
```

## Everyday

- Run one pass now: `make backup`.
- Logs: `docker compose --env-file .env -f deploy/compute-m5pro-48gb/compose.infra.yaml logs db-backup`.
  A pass logs `dumped …`, then `replica replaced with …` or `replica sync disabled`.
- `make ps` shows `db-backup` as unhealthy once no pass has succeeded for two hours.

## Moving the database from Neon to the Mac (once)

Until step 7 switches `DATABASE_URL`, the app keeps using Neon, so steps 0–6 change nothing the
user sees. The commands use `postgres:16-alpine`. If step 1 shows another major version, pin that
version first and release again; ADR 0014 says where it is pinned.

0. **Prepare.** Add these to `.env`:
   - `POSTGRES_USER`, `POSTGRES_PASSWORD` (generate a strong one) and `POSTGRES_DB`;
   - `REPLICA_DATABASE_URL=`, left blank for now.

   Then run `make roll-out`. It starts an **empty** local `postgres` and a `db-backup` that only
   dumps locally, while the app still serves from Neon.
1. **Check Neon's version** without printing the URL. Use Neon's direct host, not `-pooler`.
   asyncpg's `ssl=require` is libpq's `sslmode=require`.
   ```sh
   NEON_URL=$(sed -n 's/^DATABASE_URL=//p' .env | sed 's/+asyncpg//; s/ssl=require/sslmode=require/')
   docker run --rm postgres:16-alpine psql "$NEON_URL" -tAc 'show server_version'
   ```
2. **Make a rollback point.** In the Neon console, create a branch named `pre-local-cutover`.
3. **Stop writes:** `make stop-app`.
4. **Dump Neon.**
   ```sh
   install -d -m 700 ~/productivity-system-cutover
   docker run --rm -v ~/productivity-system-cutover:/dump postgres:16-alpine \
     pg_dump "$NEON_URL" -Fc --no-owner --no-privileges -f /dump/neon.dump
   ```
5. **Restore it locally.** The local database is still empty, because no migration has run against
   it.
   ```sh
   set -a; . ./.env; set +a
   docker run --rm --network productivity_system_net -v ~/productivity-system-cutover:/dump \
     -e PGPASSWORD="$POSTGRES_PASSWORD" postgres:16-alpine \
     pg_restore -h postgres -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
       --no-owner --no-privileges --single-transaction --exit-on-error /dump/neon.dump
   ```
6. **Compare the two databases.** Run the same query on both and diff the output.
   ```sh
   cat > ~/productivity-system-cutover/counts.sql <<'SQL'
   select table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I',
     table_schema, table_name), false, true, '')))[1]::text::int
   from information_schema.tables
   where table_schema = 'public' and table_type = 'BASE TABLE' order by 1;
   select version_num from alembic_version;
   SQL
   docker run --rm -v ~/productivity-system-cutover:/dump postgres:16-alpine \
     psql "$NEON_URL" -tA -f /dump/counts.sql > ~/productivity-system-cutover/neon.txt
   docker run --rm --network productivity_system_net -v ~/productivity-system-cutover:/dump \
     -e PGPASSWORD="$POSTGRES_PASSWORD" postgres:16-alpine \
     psql -h postgres -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -f /dump/counts.sql \
     > ~/productivity-system-cutover/local.txt
   diff ~/productivity-system-cutover/neon.txt ~/productivity-system-cutover/local.txt && echo identical
   ```
7. **Switch the app to the local database.** In `.env`, set
   `DATABASE_URL=postgresql+asyncpg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@postgres:5432/<POSTGRES_DB>`.
   Then run `make start-app`; its migration step has nothing to do. Log in and look at tickets,
   sprints, learning and materials.
8. **Turn on the Neon copy.** In `.env`, set `REPLICA_DATABASE_URL` to `$NEON_URL`'s value. Then
   run `make start-infra`, which recreates `db-backup` with the new value, and `make backup`. Re-run
   step 6's Neon half and diff it again.
9. **Clean up after about a week.** Delete `~/productivity-system-cutover`, which holds a full copy
   of the data, and the Neon branch.

**Going back to Neon** works at any step: run `make stop-app`, point `DATABASE_URL` at Neon again,
then run `make start-app`. Before step 8, Neon still holds the data exactly as it was when you
switched. After step 8, it is at most an hour behind the Mac. Either way, the `pre-local-cutover`
branch is a further fallback.

## Restoring from a backup

Run this with the app stopped (`make stop-app`).

- **From a local dump:** list the dumps with
  `docker compose --env-file .env -f deploy/compute-m5pro-48gb/compose.infra.yaml exec db-backup ls /backups`.
  Then load one into the local database:
  ```sh
  docker compose --env-file .env -f deploy/compute-m5pro-48gb/compose.infra.yaml exec db-backup \
    sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -h postgres -U "$POSTGRES_USER" \
      -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-privileges --single-transaction \
      --exit-on-error /backups/<name>.dump'
  ```
- **From Neon,** when the Mac's data is gone: on a fresh `make start-infra`, repeat steps 4–6 of
  the move above. Set `REPLICA_DATABASE_URL` blank first, so a pass can't overwrite Neon with the
  empty database.
