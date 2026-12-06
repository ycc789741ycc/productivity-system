# The standard targets (design guideline, command/targets.md; ADR 0016):
#
#   build-infra -> build-app -> start-infra -> migrate-up -> start-app
#   shutdown:    stop-app -> stop-infra
#   test-unit          nothing running; in a container with no network
#   test-integration   after start-infra and migrate-up
#   migrate-down       on demand, local only, never a dependency
#   logs               any time; reads, never starts
#
# Build never starts. Start never builds. App targets never start infra.
# Tests and the gates (lint, typecheck, scan) run in containers too, from the
# `test` stage build-app builds, and never build or start anything.
#
# Machines (docs/decisions/0001). What runs here, from which image stage and
# under which names is the machine's folder in deploy/, named by the one line
# in .machine (git-ignored; .machine.example says `local`):
#   local               a developer's laptop: its own Postgres, the `dev`
#                       images, the source bind-mounted and reloading on save
#   compute-m5pro-48gb  production on the operator's Mac: the `prod` images
#                       and its own Postgres, backed up off-site (ADR 0014),
#                       from a release tag
#   ci                  CI's runner (ADR 0015): the `prod` images, nothing
#                       mounted, its own throwaway Postgres
# .env holds only what the application reads, and secrets; nothing about the
# machine's shape. The machine decides the image too, so there is no MODE.
# Deploying is `make release` in a development checkout, then `make roll-out`
# in the deployed one (docs/decisions/0002).

SHELL := /bin/bash
.DEFAULT_GOAL := help

ifeq ($(origin MODE),command line)
$(error MODE is gone (docs/decisions/0001): the machine named in .machine decides. local runs the dev images, compute-m5pro-48gb the prod ones)
endif

ENV_FILE := .env

MACHINE            := $(strip $(shell cat .machine 2>/dev/null))
MACHINE_DIR        := deploy/$(MACHINE)
APP_COMPOSE_FILE   := $(MACHINE_DIR)/compose.app.yaml
INFRA_COMPOSE_FILE := $(MACHINE_DIR)/compose.infra.yaml

# The names this machine's files give the two compose projects and their
# shared network, read from the files themselves so they are written once.
APP_PROJECT   := $(shell sed -n 's/^name: *//p' $(APP_COMPOSE_FILE) 2>/dev/null)
INFRA_PROJECT := $(shell sed -n 's/^name: *//p' $(INFRA_COMPOSE_FILE) 2>/dev/null)
NETWORK       := $(shell sed -n '/^networks:/,/^[^ ]/s/^    name: *//p' $(INFRA_COMPOSE_FILE) 2>/dev/null)
export APP_PROJECT INFRA_PROJECT

COMPOSE_APP   := docker compose --env-file $(ENV_FILE) -f $(APP_COMPOSE_FILE)
COMPOSE_INFRA := docker compose --env-file $(ENV_FILE) -f $(INFRA_COMPOSE_FILE)
# Every profile, the one-off `migrate` included: what builds and stops use.
ALL_PROFILES  := --profile '*'

# The tag this machine's images carry: local's `dev` stage is `:dev`; every
# other machine runs the `prod` stage, tagged `:prod` where it is deployed and
# `:ci` on ci, so a ci checkout never replaces a deployed machine's images on
# a shared host.
IMAGE_TAG := $(if $(filter local,$(MACHINE)),dev,$(if $(filter ci,$(MACHINE)),ci,prod))

# check-env runs in this machine's backend image, which has sh and awk.
CHECK_ENV_IMAGE := productivity-system-backend:$(IMAGE_TAG)

# What `make scan` reads (docs/decisions/0015). The `prod` stage is what the
# compute machine runs, so it is what is scanned: this machine's images, built
# from it on ci and the compute machine. Tool versions are pinned here, where
# Dependabot does not reach, and bumped on purpose.
PROD_IMAGES       := productivity-system-backend:$(IMAGE_TAG) productivity-system-frontend:$(IMAGE_TAG) \
                     productivity-system-mcp-server:$(IMAGE_TAG)

# The `test` stage of each Dockerfile: the code and its tests baked in, every
# dependency installed. build-app builds them on every machine; the test
# targets and gates run them and nothing else (ADR 0016). Tagged per machine
# (`dev-test`, `ci-test`, `prod-test`), so a roll-out on the Mac never swaps
# the development checkout's test images for the release's.
TEST_TAG           := $(IMAGE_TAG)-test
BACKEND_TEST_IMAGE := productivity-system-backend:$(TEST_TAG)
FRONTEND_TEST_IMAGE := productivity-system-frontend:$(TEST_TAG)
MCP_TEST_IMAGE     := productivity-system-mcp-server:$(TEST_TAG)
TEST_IMAGES        := $(BACKEND_TEST_IMAGE) $(FRONTEND_TEST_IMAGE) $(MCP_TEST_IMAGE)

# Hermetic: no network at all, so a unit test cannot reach infra by accident.
RUN_HERMETIC := docker run --rm --network none

# Narrowing a run stays a variable on the same target:
#   PART=backend|frontend|mcp   one part of the repository (default: all)
#   PATTERN=expr                pytest -k / vitest -t
PARTS := backend frontend mcp
ifneq ($(PART),)
ifeq ($(filter $(PART),$(PARTS)),)
$(error PART must be one of: $(PARTS); got '$(PART)')
endif
endif
RUN_PARTS     := $(or $(PART),$(PARTS))
PYTEST_FILTER := $(if $(PATTERN),-k '$(PATTERN)')
VITEST_FILTER := $(if $(PATTERN),-t '$(PATTERN)')

SCANNER_IMAGE     := aquasec/trivy:0.74.0
# Trivy's vulnerability database, kept between its runs (one per image) and
# between scans, in a named volume: nothing on the host is mounted.
TRIVY_CACHE       := productivity-system-trivy-cache
PIP_AUDIT_VERSION := 2.10.1
TRIVY_IGNORE      := .trivyignore.yaml

.PHONY: help require-env require-machine require-own-stack require-machine-images \
        require-infra-images require-infra-up require-local require-backup require-test-images \
        build-infra build-app start-infra start-app stop-app stop-infra \
        require-backend-up require-chatgpt-env start-mcp stop-mcp restart-mcp \
        migrate-up migrate-down backup logs ps check-env reset-infra release roll-out \
        test test-unit test-integration lint typecheck format scan

help:
	@echo "This checkout's machine: $(if $(MACHINE),$(MACHINE),none: cp .machine.example .machine)"
	@echo "Standard targets:"
	@echo "  build-infra build-app start-infra migrate-up start-app stop-app stop-infra"
	@echo "  migrate-down [STEPS=n]           local only, destructive: rolls back n migrations (1)"
	@echo "  test-unit test-integration       [PART=backend|frontend|mcp] [PATTERN=expr]"
	@echo "  logs                             [SERVICE=name] [FOLLOW=no] [TAIL=n]"
	@echo "Gates (what CI runs, docs/decisions/0015):"
	@echo "  lint typecheck [PART=...]        check, never fix"
	@echo "  format [PART=...]                local only: applies ruff's fixes and Prettier"
	@echo "  scan                             what ships: needs the prod images (a ci checkout)"
	@echo "Supporting targets:"
	@echo "  test (test-unit, then test-integration) backup ps check-env"
	@echo "  reset-infra                      local only, destructive: wipes the local database"
	@echo "ChatGPT connector, beside a running start-app (docs/features/chatgpt-connector.md):"
	@echo "  start-mcp stop-mcp restart-mcp   mcp-server + tunnel-client only"
	@echo "Releasing (docs/decisions/0002):"
	@echo "  release BUMP=patch|minor|major   in a development checkout: tags origin/master"
	@echo "  roll-out [TAG=vX.Y.Z]            in the deployed checkout: builds and runs that release"

# --- guards -----------------------------------------------------------------

require-env:
	@test -f $(ENV_FILE) || { \
	  echo "ERROR: $(ENV_FILE) is missing. Copy .env.example to .env and fill it in."; \
	  exit 1; }

# Which machine this checkout is: one line in .machine, naming a folder in
# deploy/ that holds both compose files.
require-machine: require-env
	@[ -n "$(MACHINE)" ] || { \
	  echo "ERROR: .machine is missing. A laptop: cp .machine.example .machine"; \
	  echo "  A deployed place: echo <machine> > .machine, one of:"; \
	  echo "  $(sort $(patsubst deploy/%/compose.app.yaml,%,$(wildcard deploy/*/compose.app.yaml)))"; \
	  exit 1; }
	@[ -f "$(APP_COMPOSE_FILE)" ] && [ -f "$(INFRA_COMPOSE_FILE)" ] || { \
	  echo "ERROR: .machine says '$(MACHINE)', which has no compose.app.yaml and compose.infra.yaml in deploy/."; \
	  echo "  Machines: $(sort $(patsubst deploy/%/compose.app.yaml,%,$(wildcard deploy/*/compose.app.yaml)))"; \
	  exit 1; }

# A stack belongs to the checkout that started it. Two clones on one host (the
# deployment and a development one) use different machines and so different
# names; this refuses to start or stop a stack another checkout started, which
# is what a clone pointed at the wrong machine would otherwise do.
require-own-stack: require-machine
	@scripts/check-stack-owner.sh

# Start never builds: it fails here, with the command to run, when an image
# this machine runs is missing.
require-machine-images: require-machine
	@for image in $$($(COMPOSE_APP) $(ALL_PROFILES) config --images 2>/dev/null | sort -u); do \
	  docker image inspect $$image >/dev/null 2>&1 || { \
	    echo "ERROR: $$image is missing. Run: make build-app"; exit 1; }; \
	done

# The same for this machine's infra: start-infra never builds the images it
# builds itself (db-backup on the compute machine).
require-infra-images: require-machine
	@for image in $$($(COMPOSE_INFRA) config --images 2>/dev/null | sort -u); do \
	  docker image inspect $$image >/dev/null 2>&1 || { \
	    echo "ERROR: $$image is missing. Run: make build-infra"; exit 1; }; \
	done

# App targets never start infra; they fail here, with the command to run, when
# this machine's network or any of its infra services is not up.
require-infra-up: require-machine
	@docker network inspect $(NETWORK) >/dev/null 2>&1 || { \
	  echo "ERROR: $(NETWORK) does not exist: this machine's infra is not up. Run: make start-infra"; exit 1; }
	@for service in $$($(COMPOSE_INFRA) config --services); do \
	  [ -n "$$($(COMPOSE_INFRA) ps -q --status running $$service)" ] || { \
	    echo "ERROR: $$service is not running. Run: make start-infra"; exit 1; }; \
	done

require-local: require-machine
	@[ "$(MACHINE)" = local ] || { \
	  echo "ERROR: this target is for a development checkout (.machine says local), not $(MACHINE)."; exit 1; }

# Test targets and gates never build: they fail here, with the command to
# run, when a test image is missing.
require-test-images:
	@for image in $(TEST_IMAGES); do \
	  docker image inspect $$image >/dev/null 2>&1 || { \
	    echo "ERROR: $$image is missing. Run: make build-app"; exit 1; }; \
	done

# --- build ------------------------------------------------------------------

# This machine's infra images only: pulls the published ones and builds the
# rest (db-backup on the compute machine).
build-infra: require-machine
	$(COMPOSE_INFRA) pull --ignore-buildable
	$(COMPOSE_INFRA) build

# The images this machine runs (local builds the `dev` stage, every other
# machine `prod`), then each side's `test` stage for the test targets and gates.
# BUILD_CACHE=gha keeps the layers in GitHub Actions' cache between runs, so
# CI rebuilds only what a change touched (docs/decisions/0015). It needs a
# buildx builder and the Actions runtime token, which CI's workflow sets up.
# Empty, the default, builds with the local cache only, as on a laptop.
BUILD_CACHE ?=
ifeq ($(BUILD_CACHE),gha)
BUILD_APP_COMPOSE = $(COMPOSE_APP) -f $(MACHINE_DIR)/compose.build-cache.gha.yaml
test_build_cache  = --load --cache-from type=gha,scope=$(1)-test --cache-to type=gha,mode=max,scope=$(1)-test
else ifeq ($(BUILD_CACHE),)
BUILD_APP_COMPOSE = $(COMPOSE_APP)
test_build_cache  =
else
$(error BUILD_CACHE is gha or empty, not $(BUILD_CACHE))
endif

build-app: require-machine
	$(BUILD_APP_COMPOSE) $(ALL_PROFILES) build
	docker build --target test -t $(BACKEND_TEST_IMAGE) $(call test_build_cache,backend) backend
	docker build --target test -t $(FRONTEND_TEST_IMAGE) $(call test_build_cache,frontend) frontend
	docker build --target test -t $(MCP_TEST_IMAGE) $(call test_build_cache,mcp-server) mcp-server

# --- start / stop -----------------------------------------------------------

# The network is created here, outside compose, because both projects'
# files join it as external.
start-infra: require-own-stack require-infra-images
	@docker network inspect $(NETWORK) >/dev/null 2>&1 || docker network create $(NETWORK) >/dev/null
	@if [ -n "$$($(COMPOSE_INFRA) config --services)" ]; then \
	  echo "$(COMPOSE_INFRA) up -d --no-build --wait"; $(COMPOSE_INFRA) up -d --no-build --wait; \
	else \
	  echo "$(MACHINE) runs no infra service; network $(NETWORK) is ready."; \
	fi

# Pending migrations run to completion BEFORE any container serves traffic,
# and a failed migration fails the start. --wait returns once every service
# is healthy, and fails if one is not.
start-app: require-own-stack require-machine-images migrate-up
	$(COMPOSE_APP) up -d --no-build --wait --wait-timeout 180
	@echo "$(MACHINE), running here:"
	@$(COMPOSE_APP) ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'

stop-app: require-own-stack
	$(COMPOSE_APP) $(ALL_PROFILES) down --remove-orphans

# Preserves data on purpose. `make reset-infra` discards it, on local only.
stop-infra: require-own-stack
	@if [ -n "$$($(COMPOSE_INFRA) config --services)" ]; then \
	  echo "$(COMPOSE_INFRA) stop"; $(COMPOSE_INFRA) stop; \
	else \
	  echo "$(MACHINE) runs no infra service."; \
	fi

# --- ChatGPT export: mcp-server + tunnel-client on their own ---------------
# Start, stop or restart only the two ChatGPT services (docs/decisions/0004),
# leaving backend and frontend running. They join the app project, so the same
# network, and reach the backend by its service name; --no-deps keeps compose
# from touching it, so the backend must already be up (make start-app).
# `chatgpt` is local's profile for them; other machines have none, so naming
# it there changes nothing. restart-mcp recreates the containers, which is how
# a changed tunnel id, key or token in .env takes effect.

MCP_SERVICES := mcp-server tunnel-client
COMPOSE_MCP  := $(COMPOSE_APP) --profile chatgpt

require-backend-up: require-machine
	@id="$$($(COMPOSE_APP) ps -q --status running backend)"; \
	  [ -n "$$id" ] && [ "$$(docker inspect -f '{{.State.Health.Status}}' $$id)" = healthy ] || { \
	    echo "ERROR: backend is not running and healthy on $(MACHINE). Run: make start-app"; exit 1; }

# Fails fast on a blank secret instead of waiting out tunnel-client's
# healthcheck. Prints names only, never values.
require-chatgpt-env: require-env
	@missing=; for v in MCP_BACKEND_API_TOKEN CONTROL_PLANE_TUNNEL_ID CONTROL_PLANE_API_KEY; do \
	  grep -Eq "^$$v=.+" $(ENV_FILE) || missing="$$missing $$v"; done; \
	  [ -z "$$missing" ] || { \
	    echo "ERROR: blank in $(ENV_FILE):$$missing. See docs/features/chatgpt-connector.md"; exit 1; }

start-mcp: require-own-stack require-machine-images require-chatgpt-env require-backend-up
	$(COMPOSE_MCP) up -d --no-build --no-deps --wait --wait-timeout 120 $(MCP_SERVICES)
	@$(COMPOSE_MCP) ps --format 'table {{.Service}}\t{{.Status}}' $(MCP_SERVICES)

restart-mcp: require-own-stack require-machine-images require-chatgpt-env require-backend-up
	$(COMPOSE_MCP) up -d --no-build --no-deps --force-recreate --wait --wait-timeout 120 $(MCP_SERVICES)
	@$(COMPOSE_MCP) ps --format 'table {{.Service}}\t{{.Status}}' $(MCP_SERVICES)

stop-mcp: require-own-stack
	$(COMPOSE_MCP) stop $(MCP_SERVICES)
	$(COMPOSE_MCP) rm -f $(MCP_SERVICES)

# The running app's and infra's logs together, through compose. Starts
# nothing; says so when nothing runs. SERVICE=postgres narrows to one
# service, FOLLOW=no prints and exits (how a failed run dumps them), TAIL=n
# bounds the history (100).
logs: require-machine
	@COMPOSE_APP="$(COMPOSE_APP) $(ALL_PROFILES)" COMPOSE_INFRA="$(COMPOSE_INFRA)" \
	  SERVICE="$(SERVICE)" FOLLOW="$(FOLLOW)" TAIL="$(TAIL)" scripts/logs.sh

ps: require-machine
	@$(COMPOSE_INFRA) ps
	@$(COMPOSE_APP) ps

# DESTROYS local's database: removes its Postgres and the volume. Never a
# dependency of any other target, and refused anywhere but local, where the
# data is throwaway.
reset-infra: require-local require-own-stack
	$(COMPOSE_INFRA) down -v

# --- migrations -------------------------------------------------------------

# Applies every pending migration; a no-op when there are none. A one-off
# container from this machine's own image. On local it sees the mounted
# source, so a migration written a moment ago applies without a rebuild.
migrate-up: require-own-stack require-machine-images require-infra-up
	$(COMPOSE_APP) run --rm migrate

# DESTROYS what the rolled-back migrations added: rolls back the STEPS most
# recently applied migrations (1). The undo while writing a migration, so
# local only and never a dependency; a deployed database is forward-only, and
# a bad migration there is fixed by a new one (ADR 0016).
migrate-down: require-local require-own-stack require-machine-images require-infra-up
	@[[ "$(or $(STEPS),1)" =~ ^[1-9][0-9]*$$ ]] || { \
	  echo "ERROR: STEPS must be a positive number, got '$(STEPS)'."; exit 2; }
	$(COMPOSE_APP) run --rm migrate alembic downgrade -$(or $(STEPS),1)

# --- backup (docs/decisions/0014) -------------------------------------------
# One backup pass now, in the running db-backup service: a dump to its volume,
# then, when REPLICA_DATABASE_URL is set, the off-site copy replaced with it.
# Only machines whose infra runs db-backup have one.

require-backup: require-machine
	@$(COMPOSE_INFRA) config --services | grep -qx db-backup || { \
	  echo "ERROR: $(MACHINE) runs no db-backup service; its database is not backed up here."; exit 1; }

backup: require-own-stack require-backup require-infra-up
	$(COMPOSE_INFRA) exec db-backup db-backup.sh once

# --- configuration ----------------------------------------------------------

# Compares .env with .env.example. Fails on a name .env lacks or a required
# value left blank (.env.example's `# may-be-blank:` line names the optional
# ones), and lists values that differ from .env.example's and names it does
# not declare. Prints no secret: only values .env.example sets, and it leaves
# every secret blank.
check-env: require-machine
	@docker image inspect $(CHECK_ENV_IMAGE) >/dev/null 2>&1 || { \
	  echo "ERROR: $(CHECK_ENV_IMAGE) is missing. Run: make build-app"; exit 1; }
	@for f in .env.example $(ENV_FILE); do echo "### FILE $$f"; cat "$$f"; echo; done \
	  | docker run --rm -i --network none --entrypoint sh $(CHECK_ENV_IMAGE) -c "$$(cat scripts/check-env.sh)" \
	      check-env .env.example $(ENV_FILE)

# --- releasing (docs/decisions/0002) ----------------------------------------
# Both run on the host: `release` pushes a tag with your own git credentials,
# and `roll-out` checks out and restarts the stack that would contain it.

# In a development checkout: tags origin/master with the next version and
# pushes the tag. Asks first; YES=1 does not.
release:
	@BUMP="$(BUMP)" YES="$(YES)" scripts/tag-release.sh

# In the deployed checkout: builds and runs the newest release on master, or
# TAG=vX.Y.Z (how a rollback is done). Does nothing if it already runs it.
roll-out: require-machine
	@scripts/roll-out.sh "$(TAG)"

# --- tests and gates (ADR 0016) --------------------------------------------
# Each runs the `test` stage build-app built, never the host's toolchain and
# never the working tree: rebuild (make build-app) after editing source. None
# builds or starts anything. PART= and PATTERN= narrow a run (see the top).

test: test-unit test-integration

# Needs nothing running: no infra, no app, no network.
test-unit: require-test-images
ifneq ($(filter backend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(BACKEND_TEST_IMAGE) pytest tests/unit $(PYTEST_FILTER)
endif
ifneq ($(filter frontend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(FRONTEND_TEST_IMAGE) npx vitest run $(VITEST_FILTER)
endif
ifneq ($(filter mcp,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(MCP_TEST_IMAGE) pytest tests/unit $(PYTEST_FILTER)
endif

# Crosses real boundaries. Assumes infra is up and migrated; never starts it.
# The backend's suite runs on this machine's network against its Postgres,
# given only .env's DATABASE_URL, and works in a database of its own that it
# drops afterwards, so the developer's data stays as it was. The MCP server's
# suite serves real HTTP over the container's loopback, so it needs no network.
# The frontend has no integration tier.
test-integration: require-test-images
ifneq ($(filter backend,$(RUN_PARTS)),)
	@$(MAKE) --no-print-directory require-infra-up
	@url="$$(sed -n 's/^DATABASE_URL=//p' $(ENV_FILE))"; \
	  [ -n "$$url" ] || { echo "ERROR: DATABASE_URL is blank in $(ENV_FILE). Run: make check-env"; exit 1; }; \
	  echo "docker run --rm --network $(NETWORK) -e DATABASE_URL $(BACKEND_TEST_IMAGE) pytest tests/integration $(PYTEST_FILTER)"; \
	  DATABASE_URL="$$url" docker run --rm --network $(NETWORK) -e DATABASE_URL \
	    $(BACKEND_TEST_IMAGE) pytest tests/integration $(PYTEST_FILTER)
endif
ifneq ($(filter mcp,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(MCP_TEST_IMAGE) pytest tests/integration $(PYTEST_FILTER)
endif

# Lint and formatting, checked, never applied (docs/decisions/0015).
lint: require-test-images
ifneq ($(filter backend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(BACKEND_TEST_IMAGE) sh -c 'ruff check . && ruff format --check .'
endif
ifneq ($(filter frontend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(FRONTEND_TEST_IMAGE) sh -c 'npm run lint && npm run format:check'
endif
ifneq ($(filter mcp,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(MCP_TEST_IMAGE) sh -c 'ruff check . && ruff format --check .'
endif

typecheck: require-test-images
ifneq ($(filter backend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(BACKEND_TEST_IMAGE) mypy src tests
endif
ifneq ($(filter frontend,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(FRONTEND_TEST_IMAGE) npm run type-check
endif
ifneq ($(filter mcp,$(RUN_PARTS)),)
	$(RUN_HERMETIC) $(MCP_TEST_IMAGE) mypy src tests
endif

# Applies the fixes lint only reports: ruff's autofixes and formatting, and
# Prettier. It writes to the source, so it mounts the project into its test
# image (an anonymous volume keeps the image's .venv or node_modules) and runs
# as you, so the files stay yours. Local only, like every source mount.
RUN_AS_ME := docker run --rm --network none -u $(shell id -u):$(shell id -g)
format: require-local require-test-images
ifneq ($(filter backend,$(RUN_PARTS)),)
	$(RUN_AS_ME) -v "$(CURDIR)/backend":/app -v /app/.venv $(BACKEND_TEST_IMAGE) \
	  sh -c 'ruff check --fix . && ruff format .'
endif
ifneq ($(filter frontend,$(RUN_PARTS)),)
	$(RUN_AS_ME) -e npm_config_cache=/tmp/npm -v "$(CURDIR)/frontend":/app -v /app/node_modules \
	  $(FRONTEND_TEST_IMAGE) npm run format
endif
ifneq ($(filter mcp,$(RUN_PARTS)),)
	$(RUN_AS_ME) -v "$(CURDIR)/mcp-server":/app -v /app/.venv $(MCP_TEST_IMAGE) \
	  sh -c 'ruff check --fix . && ruff format .'
endif

# Dependencies and the prod images (docs/decisions/0015). Only what ships is
# audited: pip-audit reads each uv project's runtime lockfile set
# (scripts/audit-python.sh), and npm audit skips devDependencies, so a finding
# in pytest or Vite never blocks a release; Trivy scans the prod images whole.
# The prod images are built by `make build-app` on a machine that runs them
# (ci, or the compute machine). The audits run in the test images, which hold
# the lockfiles and the package managers, so the host needs neither (ADR 0016).
#
# A finding that cannot be fixed yet is excepted, with a reason and an expiry,
# in .trivyignore.yaml or <project>/pip-audit-ignore.txt; npm audit has none,
# so a transitive fix is forced with `overrides` in frontend/package.json. The
# ignore files reach the containers as variables, so nothing is mounted.
#
# The images reach Trivy as a `docker save` stream on stdin, not by mounting
# the Docker socket, which would hand the scanner root on the host.
#
# It always exits non-zero on a finding. Whether that blocks a pull request is
# CI's decision (.github/workflows/scan-gate.sh), not this target's.
scan: require-test-images
	@[ "$(IMAGE_TAG)" != dev ] || { \
	  echo "ERROR: scan covers the prod stage; local has only the dev images."; \
	  echo "  Run it in a checkout whose .machine is ci (CI does)."; exit 1; }
	@for image in $(PROD_IMAGES); do \
	  docker image inspect $$image >/dev/null 2>&1 || { \
	    echo "ERROR: $$image is missing; scan covers the prod images."; \
	    echo "  Run make build-app in a checkout whose .machine is ci (CI does)."; exit 1; }; \
	done
	@for part in backend:$(BACKEND_TEST_IMAGE) mcp-server:$(MCP_TEST_IMAGE); do \
	  project=$${part%%:*}; image=$${part#*:}; \
	  docker run --rm -i -e PROJECT=$$project -e PIP_AUDIT_VERSION=$(PIP_AUDIT_VERSION) \
	    -e PIP_AUDIT_IGNORE="$$(cat $$project/pip-audit-ignore.txt 2>/dev/null)" \
	    $$image bash -s < scripts/audit-python.sh || exit 1; \
	done
	docker run --rm $(FRONTEND_TEST_IMAGE) npm audit --omit=dev --audit-level=high
	@for image in $(PROD_IMAGES); do \
	  echo "trivy: $$image"; \
	  docker save $$image | docker run --rm -i -e TRIVY_IGNORE_YAML="$$(cat $(TRIVY_IGNORE))" \
	    -v $(TRIVY_CACHE):/root/.cache/trivy --entrypoint sh $(SCANNER_IMAGE) -c \
	    'cat > /tmp/image.tar && printf "%s\n" "$$TRIVY_IGNORE_YAML" > /tmp/ignore.yaml \
	     && trivy image --quiet --input /tmp/image.tar --ignorefile /tmp/ignore.yaml \
	       --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --ignore-unfixed' \
	    || exit 1; \
	done
