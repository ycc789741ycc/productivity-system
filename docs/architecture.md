# Architecture

This document describes the architecture of the Productivity System: a
single-user, Jira-like ticket tracker bundled with a personal news
subscription/summarization feature. It covers the system-level
deployment, the object/data model, and the responsibilities of each
backend and frontend module.

The text in `CLAUDE.md` is the authoritative product description; this
document is the technical companion that explains how the running code
is organized to deliver it.

---

## 1. System-level overview

### 1.1 Topology

The system is a three-tier web application packaged as Docker
containers and orchestrated through `docker compose` and the `Makefile`.
Each machine has a folder in `deploy/` (ADR 0001) whose app and infra files
`extend` the shared `deploy/compose.app.base.yaml` and
`deploy/compose.infra.base.yaml`; the git-ignored `.machine` names which one a
checkout uses. `local` runs the `dev` image stage (live-reload dev servers)
with its own Postgres; `compute-m5pro-48gb` is production, running the `prod`
stage (built images, nginx-served frontend) against the hosted database, from
its own checkout at a release tag (ADR 0002).

```
   ┌────────────────┐        HTTPS / cookies         ┌──────────────────┐
   │  Browser (SPA) │ ─────────────────────────────► │  Frontend (Vite) │
   │  React 19      │ ◄───────────────────────────── │  nginx in prod   │
   └────────────────┘   /api/v1/* proxied to backend └────────┬─────────┘
                                                              │ reverse proxy
                                                              ▼
                                                    ┌──────────────────┐
                                                    │  Backend         │
                                                    │  FastAPI + ASGI  │
                                                    │  (uvicorn)       │
                                                    └────────┬─────────┘
                                                             │ asyncpg
                                                             ▼
                                                    ┌──────────────────┐
                                                    │  PostgreSQL 16   │
                                                    └──────────────────┘

   ┌──────────────────┐                              ┌──────────────────┐
   │  APScheduler     │  ──── scheduled fetches ───► │  External news   │
   │  (in-process)    │                              │  websites        │
   └──────────────────┘                              └──────────────────┘
                                                             │
                                                             ▼
                                                    ┌──────────────────┐
                                                    │  AI provider     │
                                                    │  Anthropic /     │
                                                    │  OpenAI          │
                                                    └──────────────────┘
```

### 1.2 Process layout

| Service     | Responsibility                                                                |
|-------------|--------------------------------------------------------------------------------|
| `postgres`  | Primary data store, on `local` only (production's is hosted). Healthcheck-gated. |
| `migrate`   | One-off Alembic `upgrade head`, run by `make start-app` before `up`.           |
| `backend`   | FastAPI ASGI app. Hosts HTTP API plus the in-process news scheduler.           |
| `frontend`  | Vite dev server (dev) / nginx static + reverse proxy (prod) for the React SPA. |
| `mcp-server` | MCP server for ChatGPT's flashcard export: two tools, calls the backend's API with a scoped token (ADR 0004). |
| `tunnel-client` | OpenAI's Secure MCP Tunnel client: polls OpenAI outbound and forwards ChatGPT's MCP requests to `mcp-server`. |

`mcp-server` and `tunnel-client` publish no ports and run on production; on
`local` they are opt-in (`COMPOSE_PROFILES=chatgpt`). Setup and threat model:
`docs/chatgpt-flashcard-export.md`.

The backend is intentionally a single instance: the news scheduler
(`AsyncIOScheduler`) runs in-process and is not safe to replicate
without an external coordinator (see `news/scheduler.py` notes).

### 1.3 Lifespan & startup

`backend/src/productivity_system/main.py` wires up the app via a FastAPI
`lifespan` context manager:

1. Read `Settings` (Pydantic settings, `config.py`).
2. Open one `AsyncSession` and call `bootstrap_admin` — idempotent
   create/refresh of the env-var bootstrap user.
3. If `news_scheduler_enabled`, instantiate `NewsScheduler`, register a
   job for every existing `NewsSubscription` row, and store it on
   `app.state.news_scheduler`.
4. Yield (serve traffic).
5. On shutdown, gracefully stop the scheduler.

Routers are mounted under `/api/v1`. OpenAPI is exposed at
`/api/v1/docs`. The only non-prefixed route is `/health`.

### 1.4 Cross-cutting middleware

| Concern        | Location                              | Mechanism                                                                                                                                          |
|----------------|---------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| Authentication | `auth/dependencies.py`                | Server-side opaque session id in an HttpOnly cookie. Resolved as a FastAPI dependency.                                                             |
| CSRF           | `csrf.py` (`build_origin_csrf_middleware`) | Origin/Referer allow-list for state-mutating verbs. Layered on SameSite=Lax cookies.                                                          |
| Egress safety  | `news/fetcher.py` (`SafeFetcher`)     | SSRF-guarded outbound HTTP for the news pipeline (DNS resolution check, redirect re-validation, body cap). Internal API does not use this.         |
| Encryption     | `user_settings/crypto.py`             | Fernet-encrypted at rest for per-user API keys. Master key from `SETTINGS_ENCRYPTION_KEY`.                                                         |
| Sessions       | `db.get_session`                      | Per-request `AsyncSession` with auto-commit on success / rollback on exception.                                                                    |

---

## 2. Domain model & object relationships

### 2.1 Entity-relationship diagram

```mermaid
erDiagram
    User ||--o{ Session : "has"
    User ||--o{ Ticket : "owns"
    User ||--o| UserSettings : "configures"
    User ||--o{ NewsSubscription : "owns"
    User ||--o| NewsDigest : "has latest"
    User ||--o{ ModelCatalogCache : "caches"
    Ticket ||--o{ Ticket : "parent_of (SET NULL)"
    NewsSubscription ||--o{ NewsPost : "contains"

    User {
        uuid id PK
        string username UK
        string password_hash
        datetime created_at
    }

    Session {
        uuid id PK
        uuid user_id FK
        datetime created_at
        datetime last_seen_at
        datetime expires_at
    }

    Ticket {
        uuid id PK
        uuid owner_id FK
        uuid parent_id FK
        string title
        text description
        enum status
        enum priority
        datetime start_at
        datetime due_at
        datetime resolved_at
        datetime archived_at
        datetime created_at
        datetime updated_at
    }

    UserSettings {
        uuid user_id PK
        bool news_ai_enabled
        string news_ai_provider
        string news_ai_model
        bytes api_key_encrypted
        text digest_prompt
        datetime updated_at
    }

    NewsSubscription {
        uuid id PK
        uuid owner_id FK
        string name
        string source_url UK
        int max_articles
        datetime last_fetched_at
        text last_error
        datetime created_at
    }

    NewsPost {
        uuid id PK
        uuid subscription_id FK
        string url UK
        string title
        text excerpt
        jsonb summary_bullets
        datetime published_at
        datetime fetched_at
    }

    NewsDigest {
        uuid user_id PK
        text content
        datetime generated_at
    }

    ModelCatalogCache {
        uuid user_id PK
        string provider PK
        jsonb model_ids
        datetime fetched_at
    }
```

Field-level notes the diagram cannot express directly:

- `Ticket.status` ∈ `{Open, Doing, Done, Failed}`;
  `Ticket.priority` ∈ `{Low, Medium, High}`.
- `Ticket.parent_id` is a self-FK with `ON DELETE SET NULL`.
- Nullable columns: `Ticket.{description, due_at, resolved_at, archived_at, parent_id}`,
  `UserSettings.{news_ai_provider, news_ai_model, api_key_encrypted, digest_prompt}`,
  `NewsSubscription.{last_fetched_at, last_error}`,
  `NewsPost.{excerpt, published_at}`.
- `UserSettings.user_id`, `NewsDigest.user_id`, `ModelCatalogCache.user_id`
  are simultaneously PK **and** FK to `User.id`.
- `NewsSubscription.source_url` is unique per owner
  (`UNIQUE(owner_id, source_url)`); `NewsPost.url` is unique per
  subscription (`UNIQUE(subscription_id, url)`).
- `UserSettings.api_key_encrypted` stores Fernet ciphertext.
- All FKs to `User.id` cascade on user delete; `NewsPost.subscription_id`
  cascades on subscription delete.

Notes on cardinalities:

- `Ticket.parent_id` is a self-FK with `ON DELETE SET NULL` — deleting
  a parent promotes children to roots rather than cascading.
- `UserSettings`, `NewsDigest`: PK *is* `user_id`, so the relationship
  is strict 1:0..1.
- `ModelCatalogCache`: composite PK `(user_id, provider)`, so a user
  has at most one cache row per supported provider.
- All `owner_id` / `user_id` FKs cascade on user delete.

### 2.2 Ownership and isolation

Every domain row that can belong to a user carries an explicit
`owner_id` (or `user_id`) FK to `users.id`. All read paths constrain on
that column, and all queries that take a user-supplied id return `None`
(→ 404 at the router) when the row exists but belongs to someone else.
This avoids leaking row existence across accounts. There is no admin
role; the env-var bootstrap user is just a regular user.

### 2.3 Ticket hierarchy

`Ticket.parent_id` is a self-referencing FK with `ON DELETE SET NULL` —
deleting a parent promotes its children to roots rather than cascading
the delete. Cycles are rejected at the service layer (see
`tickets/service.py::_would_create_cycle`) by walking the parent chain
before applying an update; both self-parenting and longer cycles are
caught.

### 2.4 Ticket lifecycle

`tickets/lifecycle.py` is the single source of truth for the
`Open → Doing → Done | Failed` state machine. Allowed transitions are a
frozen dict; `apply_transition` is a pure function returning the new
status plus an optional `resolved_at` (set when entering a terminal
state, cleared on reopen). The service layer (`transition_ticket`) is
the only caller, which keeps the UI and the API consistent.

### 2.5 Archive

A ticket is "archived" when **either** `archived_at` is set explicitly
(user action) **or** it has been in `Done`/`Failed` with a
`resolved_at` older than `ARCHIVE_AFTER` (7 days). The state is
**derived** at query time (`tickets/service.py::_archived_predicate`)
rather than stored, so reopening a ticket automatically un-archives it
and there is no second source of truth to keep in sync.

### 2.6 News data flow

A `NewsSubscription` is one URL the user wants polled. Its
`max_articles` is the per-source top-K cap. The fetch pipeline emits
new `NewsPost` rows for previously unseen URLs (deduped by
`UNIQUE (subscription_id, url)`); summary bullets are stored as a JSONB
array on the post itself.

`NewsDigest` is a separate, free-form, cross-subscription summary
generated on demand. There is **one row per user** (the digest table
uses `user_id` as the PK); regenerating overwrites the previous content.

`ModelCatalogCache` holds a per-user, per-provider snapshot of the live
`/models` listing, refreshed lazily with a 24h TTL.

---

## 3. Backend module responsibilities

The backend is a Python 3 / FastAPI application. Source lives under
`backend/src/productivity_system/`. Each domain area is a self-contained
package with the same internal shape (`models`, `schemas`, `service`,
`router`).

```
productivity_system/
├── main.py            FastAPI factory + lifespan
├── config.py          Pydantic Settings (env-driven)
├── db.py              Async engine, session factory, Base, get_session
├── csrf.py            Origin/Referer middleware
├── health/            /health endpoint
├── auth/
│   ├── models.py      User, Session
│   ├── password.py    Argon2 hash/verify (+ fake_verify for timing)
│   ├── sessions.py    create_session / get_active_session / touch / revoke
│   ├── service.py     authenticate, register_user, bootstrap_admin
│   ├── dependencies.py get_current_user / _session / _and_user
│   ├── router.py      POST/GET/DELETE /sessions
│   └── users_router.py POST /users (open registration)
├── tickets/
│   ├── models.py      Ticket
│   ├── lifecycle.py   TicketStatus/Priority enums + apply_transition
│   ├── schemas.py     Pydantic request/response types
│   ├── service.py     CRUD, paging cursor, archive predicate, parent validation
│   └── router.py      /tickets endpoints
├── news/
│   ├── models.py      NewsSubscription, NewsPost, NewsDigest
│   ├── schemas.py     API surface
│   ├── service.py     CRUD on subscriptions/posts
│   ├── fetcher.py     SafeFetcher (SSRF guard, redirect re-validation)
│   ├── discovery.py   HTML → article-link extraction
│   ├── extractor/     ArticleExtractor protocol + readability impl
│   ├── summarizer/    Summarizer protocol + Claude/OpenAI/Null impls
│   │   ├── factory.py build_summarizer(ResolvedAIConfig)
│   │   ├── catalog.py live model-listing fetch + cache
│   │   ├── generate.py free-form text generation for digests
│   │   └── validate.py credential validation (used by Settings PATCH)
│   ├── pipeline.py    run_subscription_fetch — one fetch cycle
│   ├── scheduler.py   APScheduler glue (per-subscription job)
│   ├── digest.py      cross-subscription digest service
│   └── router.py      /news endpoints
└── user_settings/
    ├── models.py      UserSettings, ModelCatalogCache
    ├── crypto.py      Fernet encrypt/decrypt
    ├── schemas.py     API surface
    ├── service.py     get_settings_view, upsert_settings, resolve_ai_config
    └── router.py      /user/settings endpoints
```

### 3.1 `main` & `config`

`main.create_app` builds the FastAPI app, registers the CSRF middleware,
wires the v1 router, and registers the lifespan handler (admin
bootstrap + scheduler start/stop). `Settings` (pydantic-settings)
reads everything from env (`DATABASE_URL`, `ADMIN_*`, cookie flags,
`SETTINGS_ENCRYPTION_KEY`, news caps, AI provider/keys, CSRF origins).
`get_settings()` is `lru_cache`'d so the values are read once per
process.

### 3.2 `db`

Lazily creates the async SQLAlchemy engine and session factory.
`get_session` is the FastAPI dependency that yields an `AsyncSession`,
**commits on clean return** and **rolls back on exception**. This is
the single transaction boundary for HTTP-scoped writes; the news
pipeline manages its own commits because it is invoked from a
scheduler context too.

### 3.3 `auth`

- **Password handling** is argon2id via `argon2-cffi`. `fake_verify`
  hashes the supplied password against a sentinel hash when the user
  does not exist, equalizing the timing between "no such user" and
  "wrong password".
- **Sessions** are opaque server-side rows; the cookie carries the row
  id only. `touch_session` slides the expiry on every authenticated
  request. `revoke_session` deletes the row at logout.
- **Dependencies** decode the cookie, look up the session row, fetch
  the user, and surface `(Session, User)`. Any failure path raises 401
  with a `WWW-Authenticate: Cookie` header.
- **Bootstrap** creates / refreshes the env-var admin user idempotently
  during lifespan startup. The admin has no special role — it is just a
  conveniently provisioned regular account.
- **Open registration** lives in `users_router.py` so it is mounted on
  `/users` while session management is on `/sessions`.
- **`resolve_session`** is cookie-only, and so is every route built on
  `get_current_user`. A route accepts a personal API token only by depending
  on `api_tokens.require_scope(<scope>)` instead (ADR 0003).

### 3.3a `api_tokens`

- **Personal API tokens** for programs acting as a user: name, scopes,
  `pst_`-prefixed secret shown once, SHA-256 hash stored. Managed at
  `/api-tokens` with a session cookie only.
- **`require_scope(scope)`** accepts `Authorization: Bearer` with that scope
  (401 unknown/revoked, 403 missing scope) or a session cookie. Used by
  `POST /flashcards/batch` (`flashcards:create`) and `GET /flashcards/tags`
  (`flashcards:tags:read`), and nothing else.
- **`POST /flashcards/batch`** (in `flashcards`) creates up to 50 cards in one
  transaction, keyed by an `Idempotency-Key` header recorded in
  `flashcard_imports`: a repeat with the same body replays (200), a different
  body is 409.

### 3.4 `tickets`

`router` ↔ `service` ↔ `models` is the standard split. The router
translates HTTP into service calls and HTTP errors out of domain
exceptions (`InvalidParentError` → 422, `InvalidTransitionError` →
422, missing-or-not-owned ticket → 404, bad cursor → 400).

The service layer enforces:

- **Owner scoping** on every read.
- **Parent integrity**: parent must exist *and* be owned by the same
  user; cycle check via parent-chain walk.
- **Lifecycle** delegated to `lifecycle.apply_transition` (pure
  function, easy to unit-test).
- **Pagination** via opaque base64 `(created_at, id)` cursors with a
  fetch-one-extra "is there more" pattern. `MAX_LIMIT = 100`.
- **Archive**: a query-time `OR` predicate combining manual
  `archived_at` and the auto threshold; un-archiving a terminal-state
  ticket also reopens it via `apply_transition`.

### 3.5 `news`

The news feature is the most layered subsystem. It splits cleanly into:

| Layer        | Module                         | Concern                                                                                                |
|--------------|--------------------------------|--------------------------------------------------------------------------------------------------------|
| HTTP         | `router.py`                    | REST endpoints; manual refresh trigger; digest endpoints.                                              |
| CRUD         | `service.py`                   | Owner-scoped CRUD on subscriptions/posts; uniqueness conflicts → `SubscriptionConflictError`.          |
| Pipeline     | `pipeline.py`                  | `run_subscription_fetch`: home fetch → discover → diff → fan-out → persist. Per-article failures isolated. |
| Scheduling   | `scheduler.py`                 | APScheduler `IntervalTrigger` per subscription; in-process; rebuilt from DB on startup.                |
| Egress       | `fetcher.py`                   | Async HTTP client with SSRF guard (DNS resolution, IP-range deny-list, redirect re-validation, byte cap). |
| Discovery    | `discovery.py`                 | HTML parsing for article-like anchors (BeautifulSoup + lxml).                                          |
| Extraction   | `extractor/` (Protocol + impl) | HTML → `ExtractedArticle(title, text, excerpt, published_at)`. Default uses `readability-lxml`.        |
| Summarization | `summarizer/` (Protocol)      | `Summarizer.summarize(title, text) -> list[str]` bullets. Implementations: `claude`, `openai`, `null`. |
| Factory      | `summarizer/factory.py`        | Selects the implementation from a `ResolvedAIConfig`. Imports SDKs lazily.                             |
| Catalog      | `summarizer/catalog.py`        | Per-user model-list cache (24h TTL), authenticated with the user's own key. Fallback to hardcoded registry. |
| Validation   | `summarizer/validate.py`       | Probes the provider with the user's key on settings PATCH.                                             |
| Digest       | `digest.py`                    | Cross-subscription prose generation via `summarizer/generate.py`. Persists single `NewsDigest` per user. |

Per-article failures inside `_process_link` are swallowed (logged) so a
single bad URL never fails the whole cycle. The home-page fetch is the
**only** failure that is surfaced, via `subscription.last_error`.

### 3.6 `user_settings`

`UserSettings` carries per-user overrides on top of process-wide env
defaults. The two key APIs:

- `get_settings_view(db, settings, user_id)` — returns a redacted view
  (no plaintext key, last 4 chars only) plus the `available_models` map
  for the dropdown. Calls into the catalog layer wrapped in a try/except
  fallback so the settings page never 500s on a transient catalog
  failure.
- `resolve_ai_config(settings, user_settings)` — pure function. Returns
  the effective `(provider, api_key, model)` triple after applying the
  precedence rules: master switch first, then user provider override
  → env, key prefers user-stored, model is the user's stored value (if
  any). Both the news pipeline and the digest service call this with
  identical semantics so the UI's "AI status" matches what runs.

`crypto.py` wraps Fernet (AES-128-CBC + HMAC-SHA256). Master key from
`SETTINGS_ENCRYPTION_KEY`; rotation invalidates stored ciphertexts (they
silently degrade to "no key set" rather than crashing).

`ModelCatalogCache` is keyed by `(user_id, provider)`. Cached lists are
served directly when fresh; a stale or missing entry triggers an
authenticated fetch with the user's own key. Failed live fetches fall
back to the registry — the dropdown is **never** empty.

### 3.7 Schemas (Pydantic)

Every router has a sibling `schemas.py` that defines request and
response models. ORM models are converted via `model_validate(row)` —
the SQLAlchemy declarative classes are configured with
`from_attributes`. Schemas keep secrets (`api_key`) one-way: they
appear as `SecretStr` on the way in and never on the way out.

---

## 4. Frontend module responsibilities

The frontend is a Vite-built React 19 SPA. Source under `frontend/src/`.

```
src/
├── main.tsx           Bootstraps QueryClient + RouterProvider
├── routes.tsx         Route table; protects most routes with <ProtectedRoute />
├── AppShell.tsx       Top-level chrome: header, nav, outlet
├── styles.css         Single global stylesheet
├── api/
│   ├── client.ts      apiRequest wrapper (fetch + ApiError)
│   └── client.test.ts
├── auth/
│   ├── api.ts         login / register / logout / getCurrentSession
│   ├── queries.ts     useCurrentSession, useLogin/Register/Logout (TanStack Query)
│   ├── ProtectedRoute.tsx Renders <Outlet/> or redirects to /login
│   ├── LoginPage / RegisterPage / types.ts
├── tickets/
│   ├── api.ts         REST wrappers
│   ├── queries.ts     useTicketList, useTicket, useCreate/Update/Transition/Archive/Delete
│   │                  + useBoardTransitionTicket (optimistic update for Kanban DnD)
│   ├── TicketListPage Top-level switching between Kanban + Gantt views
│   ├── KanbanBoard / KanbanColumn / DraggableTicketCard  (dnd-kit)
│   ├── GanttView / GanttChart                             (custom canvas/SVG)
│   ├── TicketDetailPage / TicketCreateForm / TicketEditForm
│   ├── StatusBadge / PriorityBadge / StatusActions / TicketCard
│   ├── types.ts / dateUtils.ts
│   └── *.test.tsx     Vitest + Testing Library
├── news/
│   ├── api.ts / queries.ts
│   ├── NewsListPage / NewsDetailPage / NewsDigestPage
│   ├── NewsCreateForm / NewsEditForm
│   ├── types.ts / utils.ts
└── settings/
    ├── api.ts / queries.ts
    ├── SettingsPage   AI provider selection + API key entry + digest prompt
    └── types.ts
```

### 4.1 Conventions

- **Data layer**: TanStack Query is the single source of truth for
  server state; React state is reserved for transient UI. Each domain
  exports a `queries.ts` module with hooks that wrap the matching
  `api.ts`.
- **Routing**: react-router-dom v7. `<ProtectedRoute />` gates everything
  except `/login` and `/register` by reading `useCurrentSession`. The
  session query treats 401 as `null` rather than an error so the gate
  has a clean signal.
- **Auth**: cookies are sent automatically (`credentials: "include"` in
  `apiRequest`). The client stores nothing about the session beyond the
  TanStack Query cache; `useLogout` clears the entire cache on success.
- **Mutations**: invalidate broad keys (`["tickets"]`, etc.) on success.
  The Kanban board uses an optimistic update (`useBoardTransitionTicket`)
  with a rollback on `onError` so drag-drop feels instant.
- **Error surface**: every `apiRequest` failure becomes an `ApiError`
  carrying `status` and `detail`. UI components branch on `status` for
  401/409/422 special cases.
- **Testing**: Vitest + `@testing-library/react`. Tests are co-located.

### 4.2 Cross-domain UI flows

- **Tickets ↔ Lifecycle**: status changes go through
  `useTransitionTicket` (detail page) or `useBoardTransitionTicket`
  (Kanban DnD). The latter is the only place the UI optimistically
  mutates a list cache.
- **News ↔ Settings**: `NewsListPage` and `NewsDetailPage` show the
  current `(ai_provider, ai_model)` returned by the news endpoints.
  Those values come from the same `resolve_ai_config` the pipeline
  uses, so what the UI shows matches what would run on a refresh.
- **Settings**: model dropdown is populated from `available_models` on
  the settings response — populated by the catalog cache, refreshed
  lazily on this very GET.

---

## 5. Key request flows

### 5.1 Login

```
Browser ── POST /api/v1/sessions {username,password} ──► auth.router.login
   • authenticate(): SELECT user, verify_password (or fake_verify)
   • create_session(): INSERT sessions row, set cookie
Browser ◄── 201 + Set-Cookie: tk_session=... HttpOnly,Secure,SameSite=Lax
```

### 5.2 Authenticated ticket request

```
Browser ── GET /api/v1/tickets ──► tickets.router.list_tickets_endpoint
   • Depends(get_current_user):
       cookie → uuid → SELECT session (exp_at > now) → SELECT user
       → touch_session (slides expiry)
   • list_tickets(): WHERE owner_id = current_user.id
                     [+ status, priority, archive predicate, cursor]
   • get_session yields → commit on success
Browser ◄── 200 [{ticket}, ...]
```

### 5.3 News refresh (manual)

```
Browser ── POST /api/v1/news/subscriptions/{id}/refresh
       └─► news.router.refresh_subscription_endpoint
              • get_subscription (owner-scoped)
              • get_or_none(user_settings) → resolve_ai_config
              • build_summarizer(config) (NullSummarizer when no key)
              • SafeFetcher(...) async with
              • run_subscription_fetch():
                  1. fetch source_url (SSRF-guarded)
                  2. discover_article_links → top-K
                  3. diff vs persisted urls
                  4. for each new link, bounded concurrency:
                       fetch → extract → summarize → NewsPost
                  5. update last_fetched_at / last_error → COMMIT
              • return FetchOutcome(new, skipped, error)
```

### 5.4 News scheduled fetch

```
APScheduler  ── interval (default 24h) ──► NewsScheduler._run_job(sub_id)
   • open a fresh AsyncSession (its own scope, not request-scoped)
   • get subscription, resolve user's AI config
   • run_subscription_fetch(...) — same body as the manual flow
   • log outcome
```

The scheduler is rebuilt at startup from the DB (`register_existing`),
so subscription create/delete during runtime updates the scheduler
in-process via `register_subscription` / `unregister_subscription`
called from the router.

### 5.5 Settings PATCH (with credential validation)

```
Browser ── PATCH /api/v1/user/settings {provider, api_key, ...}
   • upsert_settings: apply payload to row (still in tx)
       - if api_key key changes → invalidate ModelCatalogCache for user
       - encrypt new key with Fernet
   • resolve_ai_config(settings, row)
   • if provider != "none" and api_key present:
       • validate_credentials(config): probe provider's /models
       • on failure: HTTPException → get_session rollback (settings revert)
   • get_settings_view: redacted view + available_models (cache-backed)
   • get_session commit
Browser ◄── 200 { ..., api_key_configured: true, api_key_last4 }
```

---

## 6. Migrations & schema evolution

Alembic owns the schema. Versions live under `backend/alembic/versions/`
and are append-only — once shipped, a migration is never edited. The
one-off `migrate` compose service runs `alembic upgrade head` to completion
as `make start-app`'s first step, and a failed migration fails the start,
guaranteeing the backend never starts against a stale schema.

The current chain (newest last):

1. `0001_initial` — users, sessions, tickets baseline
2. `0002_hierarchy_dates` — `parent_id`, `start_at`, `due_at`
3. `0003_news` — news_subscriptions, news_posts
4. `0004_user_settings` — user_settings table
5. `0005_user_settings_enabled` — `news_ai_enabled`
6. `0006_user_settings_model` — `news_ai_model`
7. `0007_tickets_archived_at` — `archived_at`
8. `0008_news_topk_digest` — per-subscription `max_articles`, news_digests
9. `0009_model_catalog_cache` — `model_catalog_cache`

---

## 7. Security posture

- **Authentication**: argon2id passwords, opaque server-side sessions in
  HttpOnly/Secure/SameSite=Lax cookies (Secure off in dev only).
- **Authorization**: every row scoped by `owner_id`/`user_id`; no admin
  role, no shared workspace.
- **API tokens**: deny by default. Only routes that name a scope accept a
  bearer token; it cannot manage tokens or reach any other route (ADR 0003).
- **ChatGPT access**: no public endpoint. ChatGPT's requests arrive through
  OpenAI's Secure MCP Tunnel to `mcp-server`, which holds only a
  flashcard-scoped token (ADR 0004).
- **CSRF**: SameSite cookies + Origin/Referer allow-list middleware on
  mutating verbs.
- **At-rest secrets**: per-user API keys encrypted with Fernet. Master
  key in env (`SETTINGS_ENCRYPTION_KEY`). DB compromise without the
  master key does not yield plaintext credentials.
- **Egress (news)**: `SafeFetcher` rejects non-HTTP(S) schemes,
  loopback/private/link-local/multicast/cloud-metadata IPs, and
  re-validates every redirect target. Body capped (`news_http_max_bytes`)
  to prevent slow-loris/amplification. Residual DNS-rebinding window is
  documented in `news/fetcher.py` and accepted for the single-user
  threat model.
- **Information leakage**: not-found / not-owned both return 404 (never
  403 with row metadata). Login uses `fake_verify` to equalize timing
  between unknown user and bad password.
- **Validation**: Pydantic schemas enforce shape and length at the HTTP
  boundary; lifecycle/parent constraints enforced at the service layer.

---

## 8. Testing tiers

(See `CLAUDE.md` for full conventions.)

- **Unit**: `backend/tests/unit/`, `frontend/src/**/*.test.{ts,tsx}`.
  Pure logic, lifecycle rules, components in isolation. No network/DB.
- **Integration**: `backend/tests/integration/` against a real Postgres
  via testcontainers. Exercises the full FastAPI + DB + auth stack.

A new feature lands with one unit test for the logic and one
integration test for the user-visible flow it exposes. A bug fix lands
with a regression test that fails before the fix.

---

## 9. Extension points

The places designed to be extended:

| Extension                     | Where                                                                |
|-------------------------------|----------------------------------------------------------------------|
| New AI provider               | Implement `Summarizer` Protocol; register in `summarizer/factory.py`; add to `MODELS_BY_PROVIDER` and `summarizer/catalog.py`. |
| Alternate article extractor   | Implement `ArticleExtractor` Protocol; pass to `NewsScheduler` / pipeline. |
| New ticket field              | Add to `Ticket` model + migration → schemas → service params → router → frontend types/forms. |
| Additional lifecycle status   | Extend `TicketStatus` and `_TRANSITIONS` in `tickets/lifecycle.py` (single source of truth). |
| Additional CSRF origins       | `CSRF_ALLOWED_ORIGINS` env var (comma-separated or JSON list).        |

Out-of-scope (per `CLAUDE.md`): multi-user sharing, assignees, roles,
sprints/epics, attachments, notifications, external integrations.
