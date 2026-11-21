# 0007. ChatGPT reads and edits tickets through the same MCP server, and can never delete one

**Status:** Accepted — 2026-11-21.

## Context

ADR 0004 connected ChatGPT to a flashcard-only MCP server through OpenAI's
Secure MCP Tunnel, with a personal API token limited to two flashcard routes
(ADR 0003). The owner now wants ChatGPT to work with their tickets too: look
them up, review progress, and create or change tickets from a conversation.

Every ticket route accepted only a session cookie, so a token could reach
none of them. Several questions had to be settled at once: where the tools
live, how far a token may reach into tickets, whether ChatGPT may delete, and
how a create survives a retry when the tunnel times out.

## Decision

- **The existing `mcp-server` gets the ticket tools.** It is renamed from
  `productivity-system-flashcards` to `productivity-system` and keeps its
  limits: no database access, no business logic, the backend's HTTP API with
  one scoped token, and the tunnel as the only way in.
- **Two new token scopes, opted into route by route:**

  | Scope | Routes |
  |---|---|
  | `tickets:read` | `GET /tickets`, `GET /tickets/{id}`, `GET /tickets/{id}/events`, `GET /tickets/stats` |
  | `tickets:write` | `POST /tickets`, `PATCH /tickets/{id}`, `PUT /tickets/{id}/status`, `PUT /tickets/{id}/archive` |

  Write does not imply read. Ownership checks are unchanged: a token acts as
  its owner, and another user's ticket is still a 404.
- **Delete stays cookie-only.** `DELETE /tickets/{id}` keeps
  `get_current_user`, there is no delete scope and no delete tool. Archiving
  is the reversible way to put a ticket away from ChatGPT.
- **Seven tools:** `list_tickets`, `get_ticket` and `get_ticket_stats` are
  marked read-only and run without a prompt; `create_ticket`, `update_ticket`,
  `change_ticket_status` and `set_ticket_archived` are writes, so ChatGPT asks
  the user before each.
- **`create_ticket` has no idempotency key.** Two tickets with the same title
  are legitimate (a weekly chore), so the content hash used for flashcards
  would silently swallow the second. When the backend is unreachable, the
  tool's error tells ChatGPT to search for the title before retrying. The
  other writes give the same result when repeated, or fail harmlessly as an
  invalid status transition.
- **Lists cut descriptions to 300 characters;** `get_ticket` returns the full
  ticket and its last 50 history events. The audit line records the tool,
  outcome, count and, for edits, the names of the changed fields — never a
  title or description.

## Consequences

- **Easier.** ChatGPT can plan and update the owner's work in a conversation,
  using the same validation, lifecycle rules and history as the web app.
- **Easier.** One server, one tunnel and one token to run and rotate.
- **Harder.** The blast radius grows. A leaked token holding both ticket
  scopes, or anyone in a ChatGPT workspace linked to the tunnel, can read
  every ticket the owner has and rewrite or archive them. Before, the worst
  case was unwanted flashcards. Revoking the token remains the immediate stop,
  and the ticket history shows what was changed.
- **Harder.** A create that times out may leave a duplicate if ChatGPT ignores
  the instruction to check first. The owner deletes it in the web app.
- **Harder.** Eight more routes accept a non-browser caller and must be
  reviewed as such whenever they change; a new ticket route stays
  cookie-only unless it names a scope.
- **Harder.** The rename and new tools mean the ChatGPT connector has to be
  refreshed, and the existing token must be replaced by one holding all four
  scopes; the old flashcard-only token gets a 403 on every ticket tool.
- The ticket instructions add to the server's instructions, which ChatGPT
  reads on every conversation that uses the connector.

## Alternatives considered

- **A second MCP server and tunnel for tickets.** Lost: twice the services,
  tunnels and tokens to run for one user, and the blast radius is the same
  token's scopes either way.
- **One `tickets` scope for read and write.** Lost: a read-only token is
  useful on its own (a reporting connector), and splitting costs one enum
  value.
- **Allow delete behind ChatGPT's confirmation.** Lost: deletion is the one
  irreversible ticket action, it promotes children to roots, and a
  confirmation dialog is easy to click through. Archive covers the need.
- **Content-hash idempotency for `create_ticket`, as for flashcards.** Lost:
  it would refuse a legitimately repeated ticket. A key that includes the
  date would still block two same-titled tickets in one day.
- **Return full descriptions in lists.** Lost: up to 100 × 10 KB fills
  ChatGPT's context with text it rarely needs; `get_ticket` has it all.
