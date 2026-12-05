#!/bin/sh
# Backs up production's Postgres (ADR 0014):
#
#   db-backup.sh          every BACKUP_INTERVAL_SECONDS, forever
#   db-backup.sh once     one pass now (make backup)
#
# A pass dumps the database to /backups/<UTC time>.dump, keeps the newest
# BACKUP_KEEP of them, then, when REPLICA_DATABASE_URL is set, replaces the
# off-site copy with that dump in a single transaction: a failed load leaves
# the previous copy whole. Each load drops and recreates the dumped objects,
# so the copy follows schema changes without migrating it separately.
#
# A pass that succeeds touches /backups/.last-ok; the healthcheck reads its
# age, so a run of failed passes turns the container unhealthy.
set -eu

: "${POSTGRES_USER:?is blank}"
: "${POSTGRES_PASSWORD:?is blank}"
: "${POSTGRES_DB:?is blank}"
BACKUP_DIR=/backups
BACKUP_KEEP="${BACKUP_KEEP:-48}"
BACKUP_INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-3600}"
REPLICA_DATABASE_URL="${REPLICA_DATABASE_URL:-}"

log() {
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) db-backup: $*"
}

prune() {
  count=$(find "$BACKUP_DIR" -maxdepth 1 -name '*.dump' | wc -l)
  excess=$((count - BACKUP_KEEP))
  if [ "$excess" -gt 0 ]; then
    # The names are UTC timestamps, so name order is age order.
    find "$BACKUP_DIR" -maxdepth 1 -name '*.dump' | sort | head -n "$excess" | xargs rm -f
  fi
}

pass() {
  file="$BACKUP_DIR/$(date -u +%Y%m%dT%H%M%SZ).dump"
  # The local credentials go to pg_dump alone, never into the environment the
  # replica's connection would read them from.
  if ! PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h postgres -U "$POSTGRES_USER" \
      -d "$POSTGRES_DB" -Fc --no-owner --no-privileges -f "$file.partial"; then
    rm -f "$file.partial"
    log "dump failed"
    return 1
  fi
  mv "$file.partial" "$file"
  prune
  log "dumped $(basename "$file")"

  if [ -z "$REPLICA_DATABASE_URL" ]; then
    log "replica sync disabled: REPLICA_DATABASE_URL is blank"
  elif pg_restore -d "$REPLICA_DATABASE_URL" --clean --if-exists --no-owner \
      --no-privileges --single-transaction --exit-on-error "$file"; then
    log "replica replaced with $(basename "$file")"
  else
    log "replica sync failed; the replica keeps its previous copy"
    return 1
  fi
  touch "$BACKUP_DIR/.last-ok"
}

if [ "${1:-}" = once ]; then
  pass
  exit
fi

while :; do
  pass || log "pass failed; retrying in ${BACKUP_INTERVAL_SECONDS}s"
  sleep "$BACKUP_INTERVAL_SECONDS"
done
