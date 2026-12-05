#!/usr/bin/env bash
# pip-audit for one uv project's production dependencies (ADR 0015), run by
# `make scan`: the lockfile's runtime set (`uv export --no-dev`), hashed, so
# pytest, mypy and ruff, which never ship, cannot block a release, and
# pip-audit resolves nothing itself.
#
# Exceptions live in <project>/pip-audit-ignore.txt, one per line: the advisory
# id, the date it expires (YYYY-MM-DD, at most 30 days on) and why. From the
# day after that date it is enforced again. A line without a date or a reason
# fails the scan.
#
# Usage: scripts/audit-python.sh <project dir> <pip-audit version>
set -euo pipefail

project="$1"
version="$2"
ignore="$project/pip-audit-ignore.txt"

today=$(date -u +%F)
flags=()
if [ -f "$ignore" ]; then
  while read -r id expires reason; do
    case "$id" in '' | \#*) continue ;; esac
    if ! [[ $expires =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && -n $reason ]]; then
      echo "ERROR: $ignore: $id needs an expiry date (YYYY-MM-DD) and a reason."
      exit 1
    fi
    if [[ $expires < $today ]]; then
      echo "pip-audit: the exception for $id expired on $expires and is enforced again."
    else
      flags+=(--ignore-vuln "$id")
    fi
  done <"$ignore"
fi

requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT
(cd "$project" && uv export --frozen --no-dev --no-emit-project --format requirements-txt --quiet) >"$requirements"

echo "pip-audit: $project production dependencies"
uvx --from "pip-audit==$version" pip-audit --disable-pip --require-hashes \
  -r "$requirements" ${flags[@]+"${flags[@]}"}
