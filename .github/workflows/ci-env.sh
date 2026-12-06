#!/usr/bin/env bash
# Builds CI's .env from the committed template, and names the machine: `ci`
# (deploy/ci/, ADR 0015).
#
# The names come from .env.example, so a new required variable fails here
# until it is given a CI value below, which is the point. Secrets are random
# per run: CI's Postgres and app live only as long as the job.
set -euo pipefail

# Never clobber a developer's environment: this only ever creates a new one.
if [ -f .env ] || [ -f .machine ]; then
  echo "ERROR: .env or .machine already exists. This script only builds a fresh CI environment."
  exit 1
fi
echo ci > .machine

pw() { python3 -c "import secrets;print(secrets.token_urlsafe(18))"; }
fernet_key() { python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"; }

PG_PW="$(pw)"

cp .env.example .env
set_value() { python3 - "$1" "$2" <<'PY'
import pathlib, sys
name, value = sys.argv[1], sys.argv[2]
path = pathlib.Path(".env")
lines = []
for line in path.read_text().splitlines():
    if line.split("=", 1)[0] == name and not line.strip().startswith("#"):
        lines.append(f"{name}={value}")
    else:
        lines.append(line)
path.write_text("\n".join(lines) + "\n")
PY
}

set_value POSTGRES_PASSWORD "$PG_PW"
# The postgres service on the ci network, not localhost.
set_value DATABASE_URL "postgresql+asyncpg://tickets:${PG_PW}@postgres:5432/tickets"
set_value ADMIN_PASSWORD "$(pw)"
set_value SETTINGS_ENCRYPTION_KEY "$(fernet_key)"
set_value ENVIRONMENT prod
set_value SESSION_COOKIE_NAME tk_session_ci

# .env.example's `# may-be-blank:` lines name what may stay empty; every other
# blank is a missing CI value.
may_be_blank=$(sed -n 's/^# may-be-blank://p' .env.example | tr ' ' '\n' | grep -v '^$' | paste -sd '|' -)
blank=$(grep -E '^[A-Z_]+=$' .env | grep -vE "^(${may_be_blank})=$" || true)
if [ -n "$blank" ]; then
  echo "These variables from .env.example have no CI value yet:"
  echo "$blank"
  exit 1
fi
echo ".env built for CI"
