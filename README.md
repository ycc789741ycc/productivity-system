# Productivity System

<p align="center">
  <img src="docs/images/hero.svg" alt="Productivity System: a sprint board, a timeline and a ChatGPT sprint proposal" width="100%">
</p>

A self-hosted, single-owner workspace for planning work and learning: a
lightweight Jira-like ticket tracker with sprints, a Gantt timeline and
progress reports, plus skill-tree learning maps, a reading library and
flashcards — with an optional ChatGPT connector that lets ChatGPT read and
draft your work through a scoped API token.

Every account is private. There are no teams, roles or shared workspaces:
each user captures, organises and tracks their own work.

## Features

- **Tickets** — title, Markdown description, status (`Open` → `Doing` →
  `Done` / `Failed`, reopenable), priority, estimate, start/due dates, and a
  parent/child hierarchy. Each ticket keeps a history and a comment stream.
- **Board and timeline** — a Kanban board of the active sprint with
  drag-and-drop transitions, and a Gantt chart with parent → child
  dependency arrows.
- **Sprints and backlog** — rank one backlog, pull tickets into 1–4 week
  sprints, and plan against a forecast from your last three sprints.
- **Progress** — weekly, monthly or per-sprint reports in tickets and
  estimated hours against your weekly capacity, including due-date slip.
- **Learning maps** — a goal broken into a graph of skills with
  prerequisites; each skill has a short test and a reading list, and unlocks
  once its prerequisites pass at 70%.
- **Knowledge library** — Markdown reading materials with sources, tags,
  sections and read state, linked to tickets and skills; Mermaid diagrams
  render inline.
- **Flashcards** — spaced-repetition cards, with optional AI-generated
  answers from a provider you configure in Settings.
- **ChatGPT connector (optional)** — an MCP server reached through OpenAI's
  secure tunnel, so ChatGPT can list and edit tickets, propose sprint plans,
  draft learning maps, grade open answers and save research. Destructive
  actions (deleting, starting/closing sprints, applying proposals) stay in
  the app. See [docs/features/chatgpt-connector.md](docs/features/chatgpt-connector.md).

## How it works

![How it works: capture, plan, do and review your work; learn through skill maps, rubric-scored tests and a linked reading library; ChatGPT drafts and you decide](docs/images/concept.svg)

<details>
<summary>Lifecycle and architecture diagrams</summary>

### Ticket lifecycle

Every ticket starts in `Open`. `Done` and `Failed` are terminal, and
reopening one sends it back to `Open` and clears its resolved time.

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Doing
    Open --> Failed
    Doing --> Open
    Doing --> Done
    Doing --> Failed
    Done --> Open: reopen
    Failed --> Open: reopen
```

### Sprint cycle

You can have at most one planned sprint and one active sprint. When you
close a sprint, its unfinished tickets move straight into the next one. The
forecast is the median of the Done hours from your last three closed
sprints.

```mermaid
flowchart LR
    Backlog[Ranked backlog] -- plan --> Planned[Planned sprint]
    Planned -- start --> Active[Active sprint<br/>Kanban board]
    Active -- close --> Closed[Closed sprint]
    Active -. "unfinished tickets" .-> Next[Next sprint]
    Closed -. "Done hours feed" .-> Forecast[Forecast]
    Forecast -.-> Planned
```

### Learning a skill

A skill's status is never stored. It is worked out from its latest test
attempt and from its prerequisites.

```mermaid
stateDiagram-v2
    [*] --> Locked: has prerequisites
    [*] --> Available: no prerequisites
    Locked --> Available: every prerequisite Completed
    Available --> Awaiting: test submitted, open answers to score
    Available --> Completed: passed (≥ 70%)
    Awaiting --> Completed: scored ≥ 70%
    Awaiting --> Available: scored below 70%
    Completed --> Awaiting: retake submitted
    Awaiting: Awaiting evaluation
```

### Architecture

```mermaid
flowchart LR
    Browser[Browser<br/>React SPA] -- "/api/v1<br/>session cookie" --> Frontend[Frontend<br/>Vite dev / nginx prod]
    Frontend -- proxy --> Backend[Backend<br/>FastAPI]
    Backend --> DB[(PostgreSQL)]
    Backend -. "flashcard answers" .-> AI[AI provider<br/>Anthropic / OpenAI / vLLM]

    subgraph connector [Optional ChatGPT connector]
        ChatGPT[ChatGPT] <-->|outbound HTTPS only| Tunnel[tunnel-client]
        Tunnel --> MCP[mcp-server]
    end
    MCP -- "scoped API token" --> Backend

    DB -. "hourly dump (production)" .-> Backup[db-backup<br/>optional off-site copy]
```

</details>

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend | Python 3.12+, FastAPI, SQLAlchemy (async), Alembic |
| Database | PostgreSQL |
| ChatGPT connector | MCP Python SDK, OpenAI `tunnel-client` |
| Tooling | uv, npm, Docker Compose, Make |

## Repository layout

```
backend/         FastAPI app, Alembic migrations, unit + integration tests
frontend/        React app (Vite)
mcp-server/      MCP server for the ChatGPT connector (its own uv package)
tunnel-client/   Image for OpenAI's tunnel client
db-backup/       Hourly Postgres dump and off-site copy (production)
deploy/          Docker Compose files, one folder per machine
scripts/         Helpers used by the Makefile
docs/            Features, architecture, decision records (ADRs) and runbooks
```

## Quick start (Docker)

Requirements: Docker with Compose, GNU Make, and `openssl`.

```bash
git clone https://github.com/ycc789741ycc/productivity-system.git
cd productivity-system

cp .machine.example .machine   # selects deploy/local
cp .env.example .env
```

Fill in the blanks in `.env`:

```bash
DATABASE_URL=postgresql+asyncpg://tickets:tickets@postgres:5432/tickets
ADMIN_PASSWORD=<a password for the bootstrap account>
SETTINGS_ENCRYPTION_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
```

Then build and start the stack:

```bash
make check-env
make build-infra && make build-app
make start-infra && make start-app   # start-app applies migrations first
```

Open <http://localhost:24880> and log in as `admin` with the password you
set, or register a new account. The API listens on `:24881` and Postgres on
`:24882`, loopback only. Source is bind-mounted, so the backend and
frontend reload on save.

Stop with `make stop-app && make stop-infra`. `make help` lists every target.

To run the ChatGPT connector locally as well, follow
[docs/features/chatgpt-connector.md](docs/features/chatgpt-connector.md) and start with
`COMPOSE_PROFILES=chatgpt make start-app`.

## Tests and checks

Everything runs in containers: the host needs Docker and Make, nothing else.
`make build-app` builds each project's `test` image with the source baked in,
so rebuild after editing before you test (ADR 0016).

```bash
make build-app
make lint typecheck     # check, never fix
make test-unit          # no network, nothing running

make start-infra && make migrate-up
make test-integration   # against the stack's Postgres, in a throwaway database
```

Narrow a run with `PART=backend|frontend|mcp` and `PATTERN=<expr>`, e.g.
`make test-unit PART=backend PATTERN=lifecycle`. `make scan` audits what
ships; it reads the prod images, so it runs in CI or on a deployed checkout.

## Deploying

A deployment is a "machine": a folder in `deploy/` describing which
services run, from which image stage, on which ports. `local` is the
development stack; `compute-m5pro-48gb` is the author's production setup and
a working example of a self-hosted deployment (production images, nginx,
hourly backups with an optional off-site copy). To deploy your own, copy that
folder, adjust names and ports, and point `.machine` at it.

Releases are `vX.Y.Z` tags: `make release BUMP=patch|minor|major` in a
development checkout, then `make roll-out` in the deployed checkout. See
[ADR 0001](docs/decisions/0001-keep-each-machines-shape-in-its-own-deploy-folder.md),
[ADR 0002](docs/decisions/0002-release-a-version-tag-built-on-the-machine.md)
and the runbooks in [docs/runbooks/](docs/runbooks/).

For any deployment reachable beyond localhost, set `ENVIRONMENT=prod`,
`COOKIE_SECURE=true` (behind HTTPS), a strong `POSTGRES_PASSWORD` and
`ADMIN_PASSWORD`, and your own `CSRF_ALLOWED_ORIGINS`.

## Documentation

Everything lives under [docs/](docs/), in four folders, each with an index:

- [docs/features/](docs/features/): what the system does, one document per
  feature, including the [ChatGPT connector](docs/features/chatgpt-connector.md)
- [docs/architecture/](docs/architecture/): how it is put together: topology,
  data model, modules and request flows
- [docs/decisions/](docs/decisions/): why, as architecture decision records
- [docs/runbooks/](docs/runbooks/): releasing, rolling back, backups and
  restores

`docs/images/` holds this README's illustrations. [CLAUDE.md](CLAUDE.md) is the
authoritative product description and the project's conventions.

## Contributing

Issues and pull requests are welcome. Before opening a PR:

- Run `make lint typecheck test-unit test-integration` (see above); CI runs
  the same targets.
- Add a unit test for new logic and an integration test for any new endpoint
  or user-visible flow; a bug fix comes with a regression test.
- Don't edit a migration that has shipped; add a new one.
- Record a decision that is costly to reverse as a new ADR in
  `docs/decisions/`.

## License

[MIT](LICENSE)
