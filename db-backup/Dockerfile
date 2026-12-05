# syntax=docker/dockerfile:1.7
#
# Production's database backup (ADR 0014): db-backup.sh on the Postgres image,
# so pg_dump and pg_restore are the server's own major version. Keep the tag
# the same as the postgres service's in deploy/compose.infra.base.yaml: pg_dump
# refuses a server newer than itself.
#
# Configuration arrives at run time through the environment, never baked in:
# POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, REPLICA_DATABASE_URL,
# BACKUP_KEEP, BACKUP_INTERVAL_SECONDS.
FROM postgres:16-alpine

COPY --chmod=0755 db-backup.sh /usr/local/bin/db-backup.sh

# A named volume mounted here starts out owned like the directory in the image.
RUN install -d -o postgres -g postgres -m 0700 /backups

USER postgres
ENTRYPOINT []
CMD ["db-backup.sh"]
