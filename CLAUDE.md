# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project overview

<!-- One paragraph: what this project is, who it serves, and the problem it solves. -->

Ticket system — a lightweight, Jira-like issue tracker where each user captures, organizes, and tracks their own work through a simple lifecycle. Tickets are private to their owner; there is no shared workspace, no role hierarchy, and no team-coordination features.

### Core concepts

- **Ticket** — the unit of work. Has an id, title, description, status, priority, scheduled `start_at` / optional `due_at`, optional `parent_id`, and timestamps (created, updated, optional resolved). Owned by the user that created it; only the owner can read or modify it.
- **Hierarchy** — tickets form a forest via `parent_id`. A child belongs to its parent (containment) and depends on it (sequencing). Cycles are rejected on the server; deleting a parent promotes its children to roots (`ON DELETE SET NULL`).
- **User** — an account in the system. Created either via open self-service registration or via the env-var bootstrap (see Authentication). Users are equal; there is no admin role.
- **Comment / note** _(optional, future)_ — free-form notes appended to a ticket over time.

### Ticket lifecycle (status)

| Status   | Meaning                                                        | Typical transitions               |
| -------- | -------------------------------------------------------------- | --------------------------------- |
| `Open`   | Created and triaged, not yet started.                          | → `Doing`, `Failed`               |
| `Doing`  | Actively being worked on by the assignee.                      | → `Done`, `Failed`, back to `Open`|
| `Done`   | Work completed and accepted. Terminal state.                   | (terminal; reopen → `Open`)       |
| `Failed` | Could not be completed (blocked, rejected, won't fix). Terminal.| (terminal; reopen → `Open`)       |

Rules:

- Every ticket starts in `Open`.
- Status changes are explicit user actions; record who changed it and when.
- `Done` and `Failed` are terminal — reopening returns the ticket to `Open` and clears the resolved timestamp.

### Minimum required fields

- `id` (server-generated, immutable)
- `title` (required, non-empty)
- `description` (optional, free text)
- `status` (one of the four above; defaults to `Open`)
- `priority` (e.g. `Low` / `Medium` / `High`)
- `parent_id` (nullable; null = root). Owner must match; cycles rejected.
- `start_at` (required, defaults to `now()` server-side); `due_at` (nullable). Drives the Gantt timeline; independent of the status lifecycle.
- `created_at`, `updated_at` (server-managed)
- `resolved_at` (nullable; set when entering `Done`/`Failed`, cleared on reopen)

### Authentication

- Username + password login.
- Passwords stored as an argon2 hash — never plaintext.
- Session managed via an opaque server-side session id in an HttpOnly, Secure (in prod), SameSite=Lax cookie; logout invalidates the session row.
- All ticket endpoints require an authenticated session; unauthenticated requests get `401`.
- **Open registration** at `POST /api/v1/users` creates a new user and starts their session. Username constraints are stricter than the login path (3-64 chars, `[a-zA-Z0-9_.-]`), passwords ≥8 chars.
- **Env-var bootstrap** still runs on startup: if `ADMIN_USERNAME` / `ADMIN_PASSWORD` are set, that account is created (or its password kept in sync) idempotently. The bootstrap account is just a regular user — no special role.
- All tickets are scoped by `owner_id`; one user cannot read, mutate, or delete another user's ticket (returns `404`, not `403`, to avoid leaking existence).

### Foundational capabilities (MVP scope)

1. Register / log in / log out.
2. Create a ticket (optionally under a parent and with `start_at` / `due_at`).
3. List the current user's tickets, with filtering by status and priority.
4. View a single ticket's details (only if you own it), including parent link and child list.
5. Update a ticket's editable fields (title, description, priority, parent_id, start_at, due_at).
6. Transition a ticket's status, validated against the lifecycle rules above.
7. Delete a ticket (with confirmation); children are promoted to root via FK `ON DELETE SET NULL`.
8. Visualize the same data two ways: a Kanban board grouped by status (drag-and-drop transitions) and a Gantt chart with parent → child dependency arrows.

### Out of scope for the initial version

Multi-user accounts, sharing, assignees/reporters, roles & permissions, sprints, epics, custom workflows, attachments, notifications, SLAs, search relevance ranking, and external integrations. Add these only if the system ever needs to grow beyond a single owner.


## Tech stack

<!-- Languages, frameworks, key libraries, runtime versions. -->

- **Frontend:** React (TypeScript)
- **Backend:** Python + FastAPI
- **Database:** PostgreSQL
- **Package manager (Python):** [uv](https://github.com/astral-sh/uv) — use `uv` for dependency resolution, lockfile management, and running scripts (`uv run ...`); do not mix with `pip`/`poetry` in this repo.
- **Package manager (Frontend):** npm — use `npm install` / `npm run`; commit `package-lock.json`. Do not mix with `pnpm`/`yarn`/`bun` in this repo.
- **Python version:** pinned in `pyproject.toml` (`[project] requires-python = "..."`); `uv` reads this to provision the matching interpreter.
- **Node version:** pinned in `package.json` via the `engines.node` field; npm enforces it when `engine-strict=true` is set in `.npmrc`.

## Repository layout

<!-- Top-level directories and what lives in each. Update as the structure grows. -->

```
.
├── .claude/        # Claude Code settings, hooks, skills
└── ...
```

## Common commands

<!-- The handful of commands used daily. Keep this list short and current. -->

All backend commands run from `backend/`.

- Install dependencies: `uv sync`
- Start local Postgres: `docker compose up -d postgres` (from repo root)
- Apply migrations: `uv run alembic upgrade head`
- Create a new migration: `uv run alembic revision -m "describe change"` (append `--autogenerate` to diff models)
- Run locally: `uv run uvicorn productivity_system.main:app --reload`
- Run unit tests: `uv run pytest tests/unit`
- Run integration tests (requires Docker): `uv run pytest tests/integration`
- Lint: `uv run ruff check`
- Format: `uv run ruff format`
- Type check: `uv run mypy src tests`

Frontend commands run from `frontend/`.

- Install dependencies: `npm install`
- Run dev server (proxies `/api/v1` to backend): `npm run dev`
- Run unit tests: `npm run test:unit`
- Lint: `npm run lint`
- Format: `npm run format` (use `format:check` in CI)
- Type check: `npm run type-check`
- Production build: `npm run build`

Full stack via Docker. Run from repo root. Every stack target takes `MODE=dev|prod` (default `dev`), which selects the compose overlay layered on `docker-compose.yml`:

- `MODE=dev` (`docker-compose.dev.yml`): live reload — source is bind-mounted from this repo, uvicorn `--reload` watches `backend/src`, Vite HMR watches `frontend/src`. React runs its development build, so StrictMode double-mounts and queries fire twice per page load.
- `MODE=prod` (`docker-compose.prod.yml`): immutable images from `backend/Dockerfile` and `frontend/Dockerfile` — uvicorn without reload, and the `vite build` bundle served by nginx (which proxies `/api` to the backend). Rebuild (`make build MODE=prod`) to pick up code changes.
- Both modes share one compose project, so starting one mode replaces the other's app containers.

- Build images: `make build` / `make build MODE=prod`
- Start the stack: `make start` / `make start MODE=prod` (auto-runs `make migrate` first, then brings up backend + frontend; URLs: `http://localhost:8088` and `:8009`)
- Restart (or switch mode) without rebuilding: `make restart MODE=prod`
- Apply migrations against a running stack: `make migrate`
- Create a new migration: `make migration name="describe change"` (dev mode only)
- Roll back the most recent migration: `make rollback`
- Tail logs: `make logs`
- Stop: `make down` (add wipe with `make reset` to drop the DB volume)
- All targets: `make help`
- Override admin creds: `ADMIN_PASSWORD=$(openssl rand -hex 16) make start`
- Override frontend host port: `FRONTEND_PORT=9000 make start`

Migrations run as a one-shot `migrator` compose service (`alembic upgrade head`) before the backend starts. The backend service has `depends_on: migrator: service_completed_successfully`, so it never starts against a stale schema in either mode. Use `make start` rather than `docker compose up` directly — the base file alone has no build or image settings; compose must be given both files (`-f docker-compose.yml -f docker-compose.<mode>.yml`).

Tests via Make (run from repo root). Tests run on the host; integration tests use testcontainers and don't need `make start` first.

- Run everything: `make test`
- Run unit tier (fast, no Docker): `make test-unit`
- Run integration tier (requires Docker): `make test-integration`
- Per-side: `make test-backend`, `make test-frontend`
- Granular: `make test-backend-unit`, `make test-backend-integration`, `make test-frontend-unit`

## Development workflow

<!-- Branch naming, commit conventions, PR process, review expectations. -->

- Base branch:
- Branch naming:
- Commit style:
- PR checklist:

## Testing conventions

Tests are split into two distinct tiers. Each tier has its own location, runtime guarantees, and rules — do not mix them.

### Unit tests

- **Goal:** verify a single function, class, or component in isolation. Fast, deterministic, no external dependencies.
- **Scope:** pure logic, validators, status-transition rules, Pydantic models, React components, hooks, utility functions.
- **Rules:**
  - No network, no filesystem, no real database, no real time (`freezegun` / `vi.useFakeTimers` instead).
  - External collaborators are mocked or stubbed.
  - Each test must run in well under a second.
- **Location & naming:**
  - Backend: `backend/tests/unit/test_*.py`
  - Frontend: co-located `*.test.ts` / `*.test.tsx` next to the source file.
- **Tooling:** `pytest` (backend), `vitest` + `@testing-library/react` (frontend).
- **Run:** `uv run pytest tests/unit` / `npm run test:unit`.

### Integration tests

- **Goal:** verify components working together against real dependencies — the parts unit tests deliberately mocked.
- **Scope:** FastAPI endpoints exercised via `TestClient` / `httpx.AsyncClient`, real PostgreSQL, real auth flow, real migrations applied.
- **Rules:**
  - Hit a **real** Postgres instance (Docker / testcontainers) — do **not** mock the database or use SQLite as a stand-in.
  - Each test gets a clean database state (transaction rollback or truncate-between-tests); never rely on ordering.
  - No mocking of code under test; only mock genuine third-party services at the network boundary.
  - Slower is acceptable, but keep the suite usable locally — target single-digit minutes.
- **Location:** `backend/tests/integration/test_*.py` (and, when needed, frontend end-to-end tests under `frontend/e2e/`).
- **Tooling:** `pytest` + `httpx` + testcontainers / docker-compose for Postgres.
- **Run:** `uv run pytest tests/integration` (requires the test database to be reachable).

### Cross-cutting

- Both tiers run in CI on every PR; merges are blocked on either failing.
- Coverage is reported per tier; do not chase a number — chase covering the lifecycle rules, auth boundaries, and error paths.
- A new feature lands with at least one unit test for the logic and one integration test for the endpoint or user-visible flow it exposes.
- A bug fix lands with a regression test that fails before the fix and passes after.

## Code style

**Default rule:** follow each language and framework's idiomatic conventions. Prefer the community-standard tool to argue with the code so humans don't have to.

### Python (backend)

- Follow [PEP 8](https://peps.python.org/pep-0008/) for style and [PEP 257](https://peps.python.org/pep-0257/) for docstrings.
- Type hints per [PEP 484](https://peps.python.org/pep-0484/) — annotate public functions, FastAPI route signatures, and Pydantic models.
- Use FastAPI idioms: dependency injection via `Depends`, Pydantic models for request/response schemas, `APIRouter` per resource, async handlers when doing I/O.
- Naming: `snake_case` for functions/variables/modules, `PascalCase` for classes, `UPPER_SNAKE_CASE` for constants.
- Tooling: **ruff** (lint + format, replaces flake8/black/isort) and **mypy** for type checking. Run via `uv run ruff check`, `uv run ruff format`, `uv run mypy`.

### TypeScript / React (frontend)

- Follow standard TypeScript and modern React conventions (function components + hooks; no class components).
- Naming: `camelCase` for variables/functions, `PascalCase` for components and types, `SCREAMING_SNAKE_CASE` for module-level constants. Component files match component name (`TicketCard.tsx`).
- Prefer named exports; reserve default exports for route/page components when the framework requires it.
- Hooks rules: call at the top level, name custom hooks `useX`, keep dependency arrays honest.
- Tooling: **ESLint** (`@typescript-eslint`, `eslint-plugin-react-hooks`) and **Prettier** for formatting. `tsc --noEmit` in CI.

### SQL / database

- `snake_case` for tables and columns; plural table names (`tickets`, `users`).
- Migrations are append-only and reviewed; never edit a migration that has shipped.

### Cross-cutting

- Let the formatter own whitespace — do not hand-tune it.
- Lint and type-check must be clean before merge; do not silence rules without a comment explaining why.
- Comments explain *why*, not *what*. Well-named identifiers do the *what*.

## Architecture notes

<!-- Non-obvious design decisions, module boundaries, data flow, invariants worth preserving. -->

-

## External services & integrations

<!-- APIs, queues, auth providers, observability tools. Where credentials live (reference, not the values). -->

-

## Security & compliance

<!-- Sensitive-data handling, authn/authz boundaries, audit-logging requirements, applicable standards. -->

- Never commit secrets, credentials, tokens, or customer data.
- Validate input at all trust boundaries.
- Follow least-privilege defaults for new endpoints and services.

## Things to avoid

<!-- Known footguns, deprecated patterns, areas under active migration. -->

-

## Useful references

<!-- Links to design docs, runbooks, dashboards, ticket trackers. -->

-
