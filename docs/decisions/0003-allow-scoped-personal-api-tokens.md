# 0003. Programs authenticate with scoped personal API tokens that each route opts into

**Status:** Accepted — 2026-11-09.

## Context

Until now the backend authenticated one way: a session cookie from a browser
login. The ChatGPT flashcard export (issue #7, ADR 0004) needs a program, the
MCP server, to create flashcards for one user without a browser.

The alternatives available inside the existing model were to give the MCP
server the user's username and password, or to let it reach the database
directly. Either gives it the whole account: tickets, news, settings and the
encrypted provider keys. The export needs two operations: create flashcards
and read the user's tag list.

## Decision

- **A user can create personal API tokens** in Settings (`POST`, `GET`,
  `DELETE /api/v1/api-tokens`). Each has a name and an explicit list of
  scopes. Managing tokens needs a session cookie; a token cannot list, mint
  or revoke tokens.
- **The secret is shown once.** It is `pst_` followed by 32 random bytes,
  URL-safe base64. Only its SHA-256 hash is stored, plus the first ten
  characters for display. 256 random bits leave nothing to brute-force, so a
  fast hash is enough and the lookup is one indexed equality match.
- **A token acts as its owner, within its scopes.** Requests send
  `Authorization: Bearer <secret>`.
- **Routes opt in, one scope at a time.** `get_current_user` stays
  cookie-only, so every existing and future route rejects tokens unless it
  explicitly depends on `require_scope(<scope>)`. That dependency accepts a
  token holding the scope or a session cookie. Two routes opt in today:

  | Route | Scope |
  |---|---|
  | `POST /api/v1/flashcards/batch` | `flashcards:create` |
  | `GET /api/v1/flashcards/tags` | `flashcards:tags:read` |

- **401 vs 403.** An unknown, revoked or malformed token is 401. A valid token
  without the scope is 403; its holder already proved it holds one of this
  user's tokens, so naming the missing scope leaks nothing.
- **Revoking deletes the row,** so the secret stops working on the next
  request. `last_used_at` is stamped on each use so the owner can spot a
  stale or misused token. A user may hold at most 20 tokens.

## Consequences

- **Easier.** A program can do one narrow thing for a user, and the owner can
  see it, limit it and cut it off without touching their password.
- **Easier.** Adding a scope is a deliberate act: a new `ApiTokenScope` value
  and a route that names it. Nothing widens by default.
- **Harder.** There is now a second credential type to protect. A leaked token
  works until revoked; there is no expiry. Rotation is manual: create a new
  token, update the program, revoke the old one.
- **Harder.** Every route that opts in must be reviewed for what a non-browser
  caller can do with it. A scope that grants a broad route undoes the point.
- **Harder.** Tokens bypass the CSRF origin check, because they carry no
  cookie and send no `Origin`. That is safe only because a browser never
  attaches the bearer header on its own; the frontend must never store a
  token where page scripts send it automatically.
- Each token use writes `last_used_at`, one extra update per request.

## Alternatives considered

- **Give the MCP server the user's password.** Lost: full account access, and
  revoking it means changing the password everywhere.
- **Let the MCP server use the database.** Lost: skips every validation and
  ownership check in the API, and hands it `DATABASE_URL`.
- **OAuth 2.1 authorization server in the backend.** Lost for now: real work
  (authorization endpoint, consent, refresh, client registration) for one
  machine-to-machine client that the owner configures by hand. Tokens remain a
  fit for that client if OAuth is added later for another one.
- **Tokens that work on every route, scoped later.** Lost: deny-by-default is
  the reason this is safe to ship; adding scopes to an open design means
  auditing every route afterwards.
- **Argon2 for token hashes.** Lost: it defends low-entropy passwords. For a
  256-bit random secret it adds latency to every request and rules out the
  indexed lookup.
