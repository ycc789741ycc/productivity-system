#!/usr/bin/env bash
# `make logs`: the running app's and infra's logs, read through compose. Starts
# nothing. The Makefile passes the two compose commands and the options:
#   SERVICE  one service, in whichever project runs it (default: every one)
#   FOLLOW   `no` prints what is there and exits (default: follow)
#   TAIL     lines of history per service (default: 100)
set -euo pipefail

read -r -a app <<<"$COMPOSE_APP"
read -r -a infra <<<"$COMPOSE_INFRA"
service=${SERVICE:-}

options=(--tail "${TAIL:-100}")
[ "${FOLLOW:-yes}" = no ] || options+=(--follow)

compose() { if [ "$1" = infra ]; then shift; "${infra[@]}" "$@"; else shift; "${app[@]}" "$@"; fi; }

projects=(infra app)
if [ -n "$service" ]; then
  if compose infra config --services | grep -qx "$service"; then
    projects=(infra)
  elif compose app config --services | grep -qx "$service"; then
    projects=(app)
  else
    echo "ERROR: this machine has no service named '$service'. Run: make ps" >&2
    exit 2
  fi
fi

live=()
for project in "${projects[@]}"; do
  [ -n "$(compose "$project" ps -q ${service:+"$service"} 2>/dev/null)" ] && live+=("$project")
done
if [ ${#live[@]} -eq 0 ]; then
  echo "Nothing is running${service:+ as $service}. Run: make start-infra, then make start-app" >&2
  exit 1
fi

if [ ${#live[@]} -eq 1 ]; then
  compose "${live[0]}" logs "${options[@]}" ${service:+"$service"}
  exit
fi

# Both projects: one reader each, both stopped with the script, by Ctrl-C or
# otherwise.
# Started directly, not through compose(), so $! is docker itself.
"${infra[@]}" logs "${options[@]}" &
infra_reader=$!
"${app[@]}" logs "${options[@]}" &
app_reader=$!
trap 'kill "$infra_reader" "$app_reader" 2>/dev/null || true' EXIT
trap 'exit 130' INT TERM
wait
