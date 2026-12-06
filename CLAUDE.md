# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project overview

<!-- One paragraph: what this project is, who it serves, and the problem it solves. -->

Ticket system — a lightweight, Jira-like issue tracker where each user captures, organizes, and tracks their own work through a simple lifecycle. Tickets are private to their owner; there is no shared workspace, no role hierarchy, and no team-coordination features.

### Core concepts

- **Ticket** — the unit of work. Has an id, title, description, status, priority, scheduled `start_at` / optional `due_at`, optional `parent_id`, and timestamps (created, updated, optional resolved). Owned by the user that created it; only the owner can read or modify it.
- **Hierarchy** — tickets form a forest via `parent_id`. A child belongs to its parent (containment) and depends on it (sequencing). Cycles are rejected on the server; deleting a parent promotes its children to roots (`ON DELETE SET NULL`).
- **Sprint / backlog** — a timebox (one week by default, 1–4 in Settings) the user pulls tickets into from one ranked backlog. At most one Planned and one Active sprint; closing moves unfinished tickets straight into the next sprint. Its forecast is the median Done hours of the last 3 closed sprints (ADR 0008).
- **User** — an account in the system. Created either via open self-service registration or via the env-var bootstrap (see Authentication). Users are equal; there is no admin role.
- **Learning goal / skill** — a goal's map of skills (a DAG of prerequisites), each with a short test. A skill's status (Locked, Available, Awaiting evaluation, Completed) is derived from its latest attempt and its prerequisites, never stored (ADR 0009).
- **Material** — a reading material in the owner's library: a Markdown body organised under `##` sections, http(s) sources and tags, saved by the owner or directly by ChatGPT. Links to tickets (inherited by their subtasks; a `[text](material:<id>#<section>)` reference in a description links it on save) and to learning skills as their reading list. Read state (unread, read, updated since read) is derived from `read_at`. A material created for a ticket (first of `ticket_ids`) or by a goal's map is deleted with that ticket or goal unless it is used elsewhere (ADR 0012).
- **Comment** — a Markdown note the owner leaves on a ticket; editable and deletable, deleted with its ticket, shown with history in the detail page's Activity stream. Cookie-only: no API token or ChatGPT tool reaches comments (ADR 0010).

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
- `description` (optional, Markdown source; rendered client-side, never as raw HTML — ADR 0011)
- `status` (one of the four above; defaults to `Open`)
- `priority` (e.g. `Low` / `Medium` / `High`)
- `parent_id` (nullable; null = root). Owner must match; cycles rejected.
- `start_at` (required, defaults to `now()` server-side); `due_at` (nullable). Drives the Gantt timeline; independent of the status lifecycle.
- `estimate_minutes` (nullable; one of 30, 60, 120, 240, 480, 960, shown as ½–16 hours). Feeds the Progress page with the user's `weekly_capacity_hours` (ADR 0006).
- `sprint_id` (nullable; null = in the backlog) and `rank` (order in the backlog and in a sprint; new tickets go last) (ADR 0008).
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
4. View a single ticket's details (only if you own it), including its full lineage (`ancestors`, root first, on `GET /api/v1/tickets/{id}`) and child list, and leave comments on it (`/api/v1/tickets/{id}/comments`, ADR 0010).
5. Update a ticket's editable fields (title, description, priority, parent_id, start_at, due_at).
6. Transition a ticket's status, validated against the lifecycle rules above.
7. Delete a ticket (with confirmation); children are promoted to root via FK `ON DELETE SET NULL`.
8. Visualize the same data two ways: a Kanban board of the active sprint's tickets (`GET /api/v1/tickets?sprint_id=…`, Done ones kept past the archive cutoff; no active sprint shows a link to plan one) grouped by status (drag-and-drop transitions; sorted newest first, or by due date with `GET /api/v1/tickets?sort=due`, which puts open work overdue → soonest → no due date and keeps Done/Failed newest first, one page only) and a Gantt chart with parent → child dependency arrows.
9. Review a week, month or sprint on the Progress page (`GET /api/v1/tickets/stats`, `sprint_id` for a sprint), in ticket counts and estimated hours against a weekly capacity, including due-date slip: how many days past the end of the due day Done tickets finished (Failed ones don't count).
10. Plan sprints from the ranked backlog (`/backlog`, `/sprints`) against a forecast from sprint history; review ChatGPT's sprint plan proposals and apply the parts you want (ADR 0008).
11. Learn by skill tree (`/learn`): ChatGPT turns a discussed goal into a map of skills with prerequisites and a test per skill, active at once (ADR 0013: no Draft to accept; the map can be replaced until the user's first attempt); the user takes each test (`/learn/skills/:id/test`), and open answers are scored by rubric ticks, by the user or by ChatGPT, in Evaluate (`/learn/evaluate`). A skill unlocks when all its prerequisites have passed at 70% (ADR 0009). Every skill in a map comes with a reading list of at least one material (editable in the skill panel), and a question can cite the material section it draws on; the citation is snapshotted onto the question and its answers (ADR 0012).
12. Keep reading materials (`/knowledge`, `/api/v1/materials`): save, search, read and track research, and filter the library by project (`ticket_id`: the ticket and its subtasks) or by learning goal or skill (`learning_goal_id`, `learning_skill_id`); link it to tickets (Research on the ticket detail page, with a reading panel and ancestors' materials) and to skills; render ```mermaid blocks lazily as images (ADR 0012).

### Out of scope for the initial version

Multi-user accounts, sharing, assignees/reporters, roles & permissions, epics, custom workflows, attachments, notifications, SLAs, search relevance ranking, and external integrations. Add these only if the system ever needs to grow beyond a single owner.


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

Every command is a `make` target run from the repo root, and runs in a container: the host needs Docker and Make only (ADR 0016). `make help` lists them all.

- Run the app locally: see "Full stack via Docker" below (source bind-mounted, uvicorn `--reload` and Vite HMR).
- Write a new migration by hand in `backend/alembic/versions/`, following the newest one; apply it: `make migrate-up`; undo it while writing it: `make migrate-down [STEPS=n]` (local only).
- Check: `make lint`, `make typecheck` (never fix). Fix formatting: `make format` (local only, writes to the source).
- Test: `make test-unit`, `make test-integration`. Narrow with `PART=backend|frontend|mcp` and `PATTERN=<expr>` (pytest `-k`, vitest `-t`).
- Tests and gates run the `test` image `make build-app` builds, with the source baked in: rebuild after editing.
- `uv` and `npm` stay the package managers inside the images; on the host they are only for your editor's tooling, never the contract.

Full stack via Docker. Run from repo root. Which stack a checkout runs is its **machine**: one line in the git-ignored `.machine` naming a folder in `deploy/` (ADR 0001, `docs/decisions/`). There is no `MODE`; passing it fails.

- `local` (`cp .machine.example .machine`): a development checkout. Its own Postgres in a named volume, the `dev` stage of `backend/Dockerfile` and `frontend/Dockerfile`, source bind-mounted: uvicorn `--reload` watches `backend/src`, Vite HMR watches `frontend/src`. React runs its development build, so StrictMode double-mounts and queries fire twice per page load. URLs: `http://localhost:24880` (frontend), `:24881` (backend), `:24882` (Postgres), loopback only.
- `compute-m5pro-48gb`: production on the operator's Mac, from **its own clone** (`~/repo/production/productivity-system`, where every project's production clone lives), never this one. The `prod` stage (uvicorn without reload; the `vite build` bundle served by nginx, which proxies `/api`), with its own Postgres in a named volume, which `db-backup` dumps hourly to a local volume and copies to Neon (`REPLICA_DATABASE_URL`; ADR 0014, runbook in `docs/runbooks/production-database.md`). URLs: `http://<mac>:8088` and `:8009`.
- `ci`: CI's runner (ADR 0015), written to `.machine` by `.github/workflows/ci-env.sh` with a throwaway `.env`. The `prod` stage tagged `:ci` (never `:prod`, so a `ci` checkout on the Mac can't replace production's images), nothing mounted or published, its own throwaway Postgres; names end in `-ci`.
- Compose files: `deploy/compose.app.base.yaml` / `deploy/compose.infra.base.yaml` hold what every machine shares; `deploy/<machine>/compose.{app,infra}.yaml` `extend` them with names, image stage, ports, ceilings and mounts. `.env` holds only what the app reads, plus secrets; ports and sizes live in the machine's files.
- Each machine uses its own compose project names (`-local` suffix on local, `-ci` on ci), so they run side by side, and every target refuses a stack another checkout started.

- Order: `make build-infra` → `make build-app` → `make start-infra` → `make start-app` (runs `migrate-up` first, then waits until healthy). Shutdown: `make stop-app` → `make stop-infra`. App targets never start infra; `start-app` fails with a hint if it isn't up. Start never builds.
- Apply migrations against a running stack: `make migrate-up`
- Roll back the most recent migration(s): `make migrate-down [STEPS=n]` (local only; a deployed schema is forward-only: fix a bad migration with a new release, ADR 0016, `docs/runbooks/release-and-roll-back.md`)
- Back up production now: `make backup` (one `db-backup` pass; compute machine only)
- Logs: `make logs` (app and infra; `SERVICE=name`, `FOLLOW=no`, `TAIL=n`); status: `make ps`
- Check `.env` against `.env.example`: `make check-env`
- Wipe local's database: `make reset-infra` (destructive; refused on any machine but local)
- All targets: `make help`

Releasing (ADR 0002): a release is a `vX.Y.Z` tag on `origin/master`.

- In a development checkout: `make release BUMP=patch|minor|major` tags `origin/master` and pushes the tag.
- In production's checkout: `make roll-out` checks out the newest release, builds the infra and prod images and runs `check-env` while the old release still serves, then `stop-app` + `start-app`. `make roll-out TAG=vX.Y.Z` rolls back (refused past a migration). Production's checkout is never edited; `roll-out` refuses one with local changes.

CI (ADR 0015, `.github/workflows/`): every pull request, push to master and version tag runs two jobs side by side on the `ci` machine: `checks` (`make build-app lint typecheck test-unit`) and `integration` (`make build-infra build-app start-infra migrate-up test-integration start-app`, then `make scan`). Both build with `BUILD_CACHE=gha` (layers kept in the Actions cache; CI only). Run the same targets before pushing.

- `make lint` / `make typecheck`: check, never fix (`make format` fixes, on local).
- `make scan`: pip-audit and npm audit on production dependencies (in the test images), Trivy on the prod images (needs `make build-app` on a `ci` checkout). It blocks CI only on a version tag or a change to what it reads (`scan-gate.sh`); otherwise it warns, and the daily `scan.yml` keeps one issue open while master fails it. Time-boxed exceptions: `.trivyignore.yaml`, `<project>/pip-audit-ignore.txt`.
- Dependabot opens weekly grouped minor/patch PRs (`.github/dependabot.yml`).

Tests via Make (run from repo root), in each project's `test` image (ADR 0016). Integration tests assume infra is up and migrated.

- Run everything: `make test` (`test-unit`, then `test-integration`)
- Unit tier (no network, nothing running): `make test-unit`
- Integration tier: `make start-infra && make migrate-up`, then `make test-integration`. The backend suite works in a throwaway database it creates on the stack's Postgres and drops afterwards, so local data is untouched.
- Narrow: `PART=backend|frontend|mcp`, `PATTERN=<expr>`

ChatGPT connector: tickets and flashcard export (ADRs 0003, 0004, 0007; setup in `docs/features/chatgpt-connector.md`):

- `mcp-server/` is its own uv package (MCP SDK 2.x). Its tests and gates are the same targets with `PART=mcp`. It reaches the backend only over HTTP with a scoped personal API token, never the database.
- `tunnel-client/` builds OpenAI's pinned `tunnel-client` release into an image; upgrade steps are at the top of its Dockerfile.
- Both run on production. On `local` they sit behind the `chatgpt` compose profile: `COMPOSE_PROFILES=chatgpt make start-app`.
- `make start-mcp` / `stop-mcp` / `restart-mcp` act on just `mcp-server` + `tunnel-client`, on the app's network, beside a backend that `start-app` already started (they never start it). `restart-mcp` recreates them, so it picks up changed tunnel/token values in `.env`.
- A backend route accepts an API token only if it depends on `require_scope(...)`; `get_current_user` stays cookie-only. Don't widen a token's reach by adding a scope to a broad route.
- Ticket tools (`mcp-server/src/productivity_system_mcp/ticket_tools.py`) use `tickets:read` / `tickets:write`. `DELETE /tickets/{id}` stays cookie-only on purpose: never add a delete scope or tool (ADR 0007). Ticket comments stay cookie-only too: don't add a scope or tool for them without a new ADR (ADR 0010).
- Sprint tools (`mcp-server/src/productivity_system_mcp/sprint_tools.py`): `get_sprint_planning` (`tickets:read`) and `propose_sprint_plan` (`tickets:write`). A proposal changes nothing until the user applies it in the app; starting/closing sprints, membership, order and applying a proposal stay cookie-only (ADR 0008).
- Learning tools (`mcp-server/src/productivity_system_mcp/learning_tools.py`) use `learn:read` / `learn:write` / `learn:evaluate`. ChatGPT saves maps (active at once, replaceable until the first attempt — ADR 0013), rewrites tests and scores open answers by rubric ticks; deleting a goal, deleting a skill (`DELETE /learning-skills/{id}`; never a goal's last one), taking a test, switching an attempt from ChatGPT to self-review, self-grading and confirming/overriding a score stay cookie-only, and the ChatGPT score route is token-only (`require_token_scope`) (ADR 0009). Maps may carry per-skill reading lists and question citations (ADR 0012).
- Knowledge tools (`mcp-server/src/productivity_system_mcp/knowledge_tools.py`): `search_materials` / `get_material` (`knowledge:read`), `save_material` and `update_material` (`knowledge:write`). `GET /tickets/{id}/materials` takes `tickets:read`. A token's `PATCH /materials/{id}` must carry `expected_updated_at` (409 if the material changed since), so ChatGPT never overwrites the user's edit. Deleting (one, or up to 100 at once with `POST /materials/bulk-delete`), read state and linking/unlinking by hand stay cookie-only: ChatGPT adds to the library and updates content, but never removes or reorganises (ADR 0012). The section slug rule lives in both `backend/.../knowledge/sections.py` and `frontend/src/knowledge/sections.ts`: change them together.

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
- **Run:** `make test-unit` (in a container with no network).

### Integration tests

- **Goal:** verify components working together against real dependencies — the parts unit tests deliberately mocked.
- **Scope:** FastAPI endpoints exercised via `TestClient` / `httpx.AsyncClient`, real PostgreSQL, real auth flow, real migrations applied.
- **Rules:**
  - Hit a **real** Postgres instance (the stack's, in a throwaway database; testcontainers only when run outside make) — do **not** mock the database or use SQLite as a stand-in.
  - Each test gets a clean database state (transaction rollback or truncate-between-tests); never rely on ordering.
  - No mocking of code under test; only mock genuine third-party services at the network boundary.
  - Slower is acceptable, but keep the suite usable locally — target single-digit minutes.
- **Location:** `backend/tests/integration/test_*.py` (and, when needed, frontend end-to-end tests under `frontend/e2e/`).
- **Tooling:** `pytest` + `httpx` against the compose Postgres.
- **Run:** `make test-integration` (after `make start-infra` and `make migrate-up`).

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
- Tooling: **ruff** (lint + format, replaces flake8/black/isort) and **mypy** for type checking. Run via `make lint`, `make format`, `make typecheck`.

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
