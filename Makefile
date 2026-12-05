# Standard targets (design guideline, shared-context.md):
#
#   build-infra -> build-app -> start-infra -> [migrate] -> start-app
#   shutdown:    stop-app -> stop-infra
#
# Build never starts. Start never builds. App targets never start infra.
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
SCANNER_IMAGE     := aquasec/trivy:0.74.0
PIP_AUDIT_VERSION := 2.10.1
TRIVY_IGNORE      := .trivyignore.yaml

.PHONY: help require-env require-machine require-own-stack require-machine-images \
        require-infra-images require-infra-up require-local require-backup \
        build-infra build-app start-infra start-app stop-app stop-infra \
        require-backend-up require-chatgpt-env start-mcp stop-mcp restart-mcp \
        migrate migration rollback backup logs ps check-env clean-up-infra release roll-out \
        deps lint typecheck scan \
        test test-unit test-integration \
        test-backend test-backend-unit test-backend-integration \
        test-frontend test-frontend-unit \
        test-mcp test-mcp-unit test-mcp-integration

help:
	@echo "This checkout's machine: $(if $(MACHINE),$(MACHINE),none: cp .machine.example .machine)"
	@echo "Standard targets:"
	@echo "  build-infra build-app start-infra start-app stop-app stop-infra"
	@echo "  test-unit test-integration"
	@echo "Gates (what CI runs, docs/decisions/0015):"
	@echo "  deps lint typecheck scan"
	@echo "Supporting targets:"
	@echo "  migrate migration name=\"...\" (local) rollback backup logs [FOLLOW=no] ps check-env"
	@echo "  clean-up-infra (local, destructive: wipes the local database)"
	@echo "ChatGPT connector, beside a running start-app (docs/chatgpt-connector.md):"
	@echo "  start-mcp stop-mcp restart-mcp   mcp-server + tunnel-client only"
	@echo "Releasing (docs/decisions/0002):"
	@echo "  release BUMP=patch|minor|major   in a development checkout: tags origin/master"
	@echo "  roll-out [TAG=vX.Y.Z]            in the deployed checkout: builds and runs that release"
	@echo "Tests: test test-backend test-frontend test-mcp test-backend-unit test-backend-integration"
	@echo "       test-frontend-unit test-mcp-unit test-mcp-integration"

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

# --- build ------------------------------------------------------------------

# This machine's infra images only: pulls the published ones and builds the
# rest (db-backup on the compute machine).
build-infra: require-machine
	$(COMPOSE_INFRA) pull --ignore-buildable
	$(COMPOSE_INFRA) build

# The images this machine runs: local builds the `dev` stage, every other
# machine `prod`.
build-app: require-machine
	$(COMPOSE_APP) $(ALL_PROFILES) build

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
start-app: require-own-stack require-machine-images migrate
	$(COMPOSE_APP) up -d --no-build --wait --wait-timeout 180
	@echo "$(MACHINE), running here:"
	@$(COMPOSE_APP) ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'

stop-app: require-own-stack
	$(COMPOSE_APP) $(ALL_PROFILES) down --remove-orphans

# Preserves data on purpose. `make clean-up-infra` discards it, on local only.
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
	    echo "ERROR: blank in $(ENV_FILE):$$missing. See docs/chatgpt-connector.md"; exit 1; }

start-mcp: require-own-stack require-machine-images require-chatgpt-env require-backend-up
	$(COMPOSE_MCP) up -d --no-build --no-deps --wait --wait-timeout 120 $(MCP_SERVICES)
	@$(COMPOSE_MCP) ps --format 'table {{.Service}}\t{{.Status}}' $(MCP_SERVICES)

restart-mcp: require-own-stack require-machine-images require-chatgpt-env require-backend-up
	$(COMPOSE_MCP) up -d --no-build --no-deps --force-recreate --wait --wait-timeout 120 $(MCP_SERVICES)
	@$(COMPOSE_MCP) ps --format 'table {{.Service}}\t{{.Status}}' $(MCP_SERVICES)

stop-mcp: require-own-stack
	$(COMPOSE_MCP) stop $(MCP_SERVICES)
	$(COMPOSE_MCP) rm -f $(MCP_SERVICES)

# Follows by default; FOLLOW=no prints what is there and exits, which is how
# CI dumps a failed run's logs.
FOLLOW ?= yes
logs: require-machine
	$(COMPOSE_APP) $(ALL_PROFILES) logs --tail 100 $(if $(filter no,$(FOLLOW)),,-f)

ps: require-machine
	@$(COMPOSE_INFRA) ps
	@$(COMPOSE_APP) ps

# Destructive: removes local's Postgres and its volume. Never a dependency of
# any other target, and refused anywhere but local, where the data is
# throwaway.
clean-up-infra: require-local require-own-stack
	$(COMPOSE_INFRA) down -v

# --- migrations -------------------------------------------------------------

# A one-off container from this machine's own image. On local it sees the
# mounted source, so a migration written a moment ago applies without a rebuild.
migrate: require-own-stack require-machine-images require-infra-up
	$(COMPOSE_APP) run --rm migrate

# Writes a revision file into the mounted source, so local only.
migration: require-local require-machine-images
	@if [ -z "$(name)" ]; then \
		echo "Usage: make migration name=\"describe change\""; exit 2; \
	fi
	$(COMPOSE_APP) run --rm migrate alembic revision -m "$(name)"

# Rolls the database back one revision. On a deployed machine this changes the
# production database, and the next backup pass copies the change off-site.
rollback: require-own-stack require-machine-images require-infra-up
	$(COMPOSE_APP) run --rm migrate alembic downgrade -1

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

# --- Gates (docs/decisions/0015) ------------------------------------------
# Like the tests, these run on the host with uv and npm (ADR 0001's accepted
# deviation), each tool at the version its lockfile pins. None of them needs
# anything running.

# Installs exactly what the lockfiles say, for the host-run tests and gates.
# `uv run` would sync on its own; npm does not.
deps:
	cd backend && uv sync --frozen
	cd mcp-server && uv sync --frozen
	cd frontend && npm ci

# Lint and formatting, checked, never applied.
lint:
	cd backend && uv run --frozen ruff check && uv run --frozen ruff format --check
	cd mcp-server && uv run --frozen ruff check && uv run --frozen ruff format --check
	cd frontend && npm run lint && npm run format:check

typecheck:
	cd backend && uv run --frozen mypy src tests
	cd mcp-server && uv run --frozen mypy src tests
	cd frontend && npm run type-check

# Dependencies and the prod images. Only what ships is audited: pip-audit reads
# each uv project's runtime lockfile set (scripts/audit-python.sh), and npm
# audit skips devDependencies, so a finding in pytest or Vite never blocks a
# release; Trivy scans the prod images whole. The prod images are built by
# `make build-app` on a machine that runs them (ci, or the compute machine).
#
# A finding that cannot be fixed yet is excepted, with a reason and an expiry,
# in .trivyignore.yaml or <project>/pip-audit-ignore.txt; npm audit has none,
# so a transitive fix is forced with `overrides` in frontend/package.json.
#
# The images reach Trivy as a `docker save` stream on stdin, not by mounting
# the Docker socket, which would hand the scanner root on the host.
#
# It always exits non-zero on a finding. Whether that blocks a pull request is
# CI's decision (.github/workflows/scan-gate.sh), not this target's.
scan:
	@[ "$(IMAGE_TAG)" != dev ] || { \
	  echo "ERROR: scan covers the prod stage; local has only the dev images."; \
	  echo "  Run it in a checkout whose .machine is ci (CI does)."; exit 1; }
	@for image in $(PROD_IMAGES); do \
	  docker image inspect $$image >/dev/null 2>&1 || { \
	    echo "ERROR: $$image is missing; scan covers the prod images."; \
	    echo "  Run make build-app in a checkout whose .machine is ci (CI does)."; exit 1; }; \
	done
	scripts/audit-python.sh backend $(PIP_AUDIT_VERSION)
	scripts/audit-python.sh mcp-server $(PIP_AUDIT_VERSION)
	cd frontend && npm audit --omit=dev --audit-level=high
	@for image in $(PROD_IMAGES); do \
	  echo "trivy: $$image"; \
	  docker save $$image | docker run --rm -i -e TRIVY_IGNORE_YAML="$$(cat $(TRIVY_IGNORE))" \
	    --entrypoint sh $(SCANNER_IMAGE) -c \
	    'cat > /tmp/image.tar && printf "%s\n" "$$TRIVY_IGNORE_YAML" > /tmp/ignore.yaml \
	     && trivy image --quiet --input /tmp/image.tar --ignorefile /tmp/ignore.yaml \
	       --scanners vuln --severity HIGH,CRITICAL --exit-code 1 --ignore-unfixed' \
	    || exit 1; \
	done

# --- Tests ---------------------------------------------------------------
# Tests run on the host using uv (backend) and npm (frontend), an accepted
# deviation from the guideline (docs/decisions/0001). Backend integration tests
# use testcontainers, which spins up its own ephemeral Postgres in Docker, so
# nothing needs to be started first.

test: test-unit test-integration ## Run every test (unit + integration)

test-unit: test-backend-unit test-frontend-unit test-mcp-unit ## Run unit tests (fast, no Docker)

test-integration: test-backend-integration test-mcp-integration ## Run integration tests (requires Docker)

test-backend: test-backend-unit test-backend-integration ## All backend tests

test-frontend: test-frontend-unit ## All frontend tests

test-backend-unit: ## Backend unit tests
	cd backend && uv run pytest tests/unit

test-backend-integration: ## Backend integration tests (testcontainers Postgres)
	cd backend && uv run pytest tests/integration

test-frontend-unit: ## Frontend unit tests
	cd frontend && npm run test:unit

test-mcp: test-mcp-unit test-mcp-integration ## All MCP server tests

test-mcp-unit: ## MCP server unit tests (in-process, backend mocked)
	cd mcp-server && uv run pytest tests/unit

# Real HTTP on loopback: the MCP app under uvicorn against a stand-in backend.
test-mcp-integration: ## MCP server integration tests
	cd mcp-server && uv run pytest tests/integration
