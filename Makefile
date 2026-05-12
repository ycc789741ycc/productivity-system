SHELL := /bin/bash
COMPOSE := docker compose

.PHONY: help \
        build start stop down reset logs ps restart rebuild \
        start-infra stop-infra \
        migrate migration rollback \
        test test-unit test-integration \
        test-backend test-backend-unit test-backend-integration \
        test-frontend test-frontend-unit

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "Targets:\n"} /^[a-zA-Z][a-zA-Z0-9_-]*:.*?##/ { printf "  \033[36m%-26s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# --- Stack ---------------------------------------------------------------

build: ## Build all Docker images
	$(COMPOSE) build

start: migrate ## Start backend and frontend in the background (auto-runs migrations first)
	$(COMPOSE) up -d backend frontend
	@echo
	@echo "Frontend: http://localhost:$${FRONTEND_PORT:-8088}"
	@echo "Backend:  http://localhost:8000"
	@echo "Logs:     make logs"

stop: ## Stop backend and frontend (containers preserved)
	$(COMPOSE) stop backend frontend

start-infra: ## Start only infrastructure services (postgres)
	$(COMPOSE) up -d postgres

stop-infra: ## Stop only infrastructure services (postgres)
	$(COMPOSE) stop postgres

down: ## Stop and remove containers and the network
	$(COMPOSE) down

reset: ## Tear everything down AND wipe the database volume
	$(COMPOSE) down -v

logs: ## Tail logs from all services
	$(COMPOSE) logs -f

ps: ## Show service status
	$(COMPOSE) ps

restart: ## Restart all services without rebuilding
	$(COMPOSE) restart

rebuild: ## Rebuild images and recreate containers (also refreshes the node_modules volume)
	$(COMPOSE) build
	$(COMPOSE) up -d --force-recreate --renew-anon-volumes

# --- Database migrations -------------------------------------------------
# `make start` depends on `migrate`, so a `docker compose up` always sees an
# up-to-date schema. Use `make migrate` on its own to apply a freshly added
# revision to a running stack without restarting the backend.

migrate:
	$(COMPOSE) run --rm migrator

migration: ## Create a new empty migration: make migration name="describe change"
	@if [ -z "$(name)" ]; then \
		echo "Usage: make migration name=\"describe change\""; exit 2; \
	fi
	$(COMPOSE) run --rm migrator alembic revision -m "$(name)"

rollback: ## Roll back the most recent migration
	$(COMPOSE) run --rm migrator alembic downgrade -1

# --- Tests ---------------------------------------------------------------
# Tests run on the host using uv (backend) and npm (frontend). Backend
# integration tests use testcontainers, which spins up its own ephemeral
# Postgres in Docker — no need to `make start` first.

test: test-unit test-integration ## Run every test (unit + integration)

test-unit: test-backend-unit test-frontend-unit ## Run unit tests (fast, no Docker)

test-integration: test-backend-integration ## Run integration tests (requires Docker)

test-backend: test-backend-unit test-backend-integration ## All backend tests

test-frontend: test-frontend-unit ## All frontend tests

test-backend-unit: ## Backend unit tests
	cd backend && uv run pytest tests/unit

test-backend-integration: ## Backend integration tests (testcontainers Postgres)
	cd backend && uv run pytest tests/integration

test-frontend-unit: ## Frontend unit tests
	cd frontend && npm run test:unit
