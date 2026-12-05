#!/usr/bin/env bash
# pip-audit for one uv project's production dependencies (ADR 0015), run by
# `make scan` inside that project's test image (ADR 0016), which holds its
# lockfile and uv: the script arrives on stdin, so nothing is mounted. It reads
# the lockfile's runtime set (`uv export --no-dev`), hashed, so pytest, mypy and
# ruff, which never ship, cannot block a release, and pip-audit resolves
# nothing itself.
#
# Exceptions live in <project>/pip-audit-ignore.txt, passed in as
# PIP_AUDIT_IGNORE, one per line: the advisory id, the date it expires
# (YYYY-MM-DD, at most 30 days on) and why. From the day after that date it is
# enforced again. A line without a date or a reason fails the scan.
#
# Environment: PROJECT (its name, for messages), PIP_AUDIT_VERSION,
# PIP_AUDIT_IGNORE (may be empty).
set -euo pipefail

: "${PROJECT:?}" "${PIP_AUDIT_VERSION:?}"

today=$(date -u +%F)
flags=()
while read -r id expires reason; do
  case "$id" in '' | \#*) continue ;; esac
  if ! [[ $expires =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && -n $reason ]]; then
    echo "ERROR: $PROJECT/pip-audit-ignore.txt: $id needs an expiry date (YYYY-MM-DD) and a reason."
    exit 1
  fi
  if [[ $expires < $today ]]; then
    echo "pip-audit: the exception for $id expired on $expires and is enforced again."
  else
    flags+=(--ignore-vuln "$id")
  fi
done <<<"${PIP_AUDIT_IGNORE:-}"

requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
uv export --frozen --no-dev --no-emit-project --format requirements-txt --quiet >"$requirements"

echo "pip-audit: $PROJECT production dependencies"
uv tool run --quiet --from "pip-audit==$PIP_AUDIT_VERSION" pip-audit --disable-pip --require-hashes \
  -r "$requirements" ${flags[@]+"${flags[@]}"}
