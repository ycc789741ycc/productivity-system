#!/usr/bin/env bash
# Rolls a deployed machine out to a release (ADR 0002):
#
#   roll-out.sh [vX.Y.Z]
#
# With no version, the newest version tag on origin/master; with one, that
# version, which is also how a rollback is done. In order:
#
#   1. refuses `local` (it builds its own images) and a checkout with local
#      changes (a deployed checkout is never edited: drift is reported, not
#      overwritten);
#   2. does nothing if this machine already runs that version;
#   3. refuses a rollback past a migration: the older code cannot downgrade
#      the schema the newer one left;
#   4. checks out the tag, detached, so the compose files, Makefile and scripts
#      are the release's own;
#   5. builds the infra and prod images, runs check-env and starts infra
#      while the old release still serves, so whatever can fail fails before
#      anything is stopped;
#   6. stop-app, then start-app, which migrates first and waits until healthy;
#   7. records the version in .rollout/deployed and appends to .rollout/log.
#
# Runs git and make on the host rather than in a container: it checks out the
# code that defines the stack and stops and starts it, so it must outlive both.
#
# The body is one function, read whole before it runs, because step 4
# rewrites this very file.
set -euo pipefail

roll_out() {
  cd "$(dirname "$0")/.."
  local version_pattern='^v[0-9]+\.[0-9]+\.[0-9]+$'
  local requested="${1:-}"

  local machine
  machine="$(cat .machine 2>/dev/null || true)"
  case "$machine" in
    '') echo "ERROR: .machine is missing; a deployed machine names itself there."; return 1 ;;
    local) echo "ERROR: local builds its own images from the working tree; roll-out is for a deployed machine."; return 1 ;;
  esac

  local changes
  changes="$(git status --porcelain --untracked-files=no)"
  if [ -n "$changes" ]; then
    echo "ERROR: this checkout has local changes, and a deployed checkout is never edited:"
    echo "$changes" | sed 's/^/  /'
    echo "  Put them in a pull request, then git checkout -- . here."
    return 1
  fi

  git fetch --quiet --tags origin

  local tag
  if [ -n "$requested" ]; then
    if ! [[ "$requested" =~ $version_pattern ]]; then
      echo "ERROR: TAG must look like v1.2.3 (got '${requested}')."
      return 1
    fi
    git rev-parse -q --verify "refs/tags/${requested}" >/dev/null || {
      echo "ERROR: there is no tag ${requested}."; return 1; }
    git merge-base --is-ancestor "${requested}^{commit}" origin/master || {
      echo "ERROR: ${requested} is not on origin/master; only a release on master is rolled out."; return 1; }
    tag="$requested"
  else
    tag="$(git tag --merged origin/master -l 'v*' | grep -E "$version_pattern" \
      | sed 's/^v//' | sort -t. -k1,1n -k2,2n -k3,3n | tail -n 1 | sed 's/^./v&/' || true)"
    [ -n "$tag" ] || {
      echo "ERROR: origin/master has no release yet. Make one from a development checkout: make release BUMP=minor"
      return 1; }
  fi

  local deployed
  deployed="$(cat .rollout/deployed 2>/dev/null || true)"
  if [ "$deployed" = "$tag" ]; then
    echo "${machine} already runs ${tag}. Nothing to do."
    return 0
  fi

  # A migration the running release has and the target lacks means the target
  # is older than the schema. Its code would start against tables it does not
  # know, and it carries no downgrade for them.
  if [ -n "$deployed" ] && git rev-parse -q --verify "refs/tags/${deployed}" >/dev/null; then
    local newer_migrations
    newer_migrations="$(git diff --name-only --diff-filter=A "$tag" "$deployed" -- backend/alembic/versions)"
    if [ -n "$newer_migrations" ]; then
      echo "ERROR: ${deployed} migrated the schema past what ${tag} knows:"
      echo "$newer_migrations" | sed 's/^/  /'
      echo "  A rollback past a migration does not work; fix forward with a new release."
      return 1
    fi
  fi

  echo "Rolling ${machine} out to ${tag}${deployed:+ (from ${deployed})}."
  git -c advice.detachedHead=false checkout --quiet "$tag"

  # Everything that can fail before anything is stopped.
  make --no-print-directory build-infra
  make --no-print-directory build-app
  make --no-print-directory check-env
  make --no-print-directory start-infra

  local step=stop-app
  if ! make --no-print-directory stop-app || { step=start-app; ! make --no-print-directory start-app; }; then
    echo
    echo "ERROR: ${step} failed on ${tag}; this machine's app may be down."
    [ -n "$deployed" ] && echo "  Roll back: make roll-out TAG=${deployed}"
    return 1
  fi

  mkdir -p .rollout
  echo "$tag" > .rollout/deployed
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${machine} ${deployed:-none} -> ${tag}" >> .rollout/log
  echo
  echo "${machine} now runs ${tag}."
}

roll_out "$@"
