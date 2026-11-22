# 0010. Ticket comments are plain-text notes kept in the app; a ticket's detail carries its whole ancestor chain

**Status:** Accepted — 2026-11-22.

## Context

Two gaps showed on the ticket detail page. First, a subtask showed only its
direct parent, and only when that parent was among the first 100 tickets the
page loads, so a deep or old tree lost its lineage without a sign. Second,
there was nowhere to keep running notes on a ticket: the description gets
overwritten, and history records what changed, not why.

Comments raise questions that are costly to change later: whether they are
history rows or their own table, whether ChatGPT can see them through the
connector (ADR 0007), and what text format they are stored in.

## Decision

- **Comments get their own table, `ticket_comments`** (`id`, `ticket_id`,
  `owner_id`, `body`, `created_at`, `updated_at`). Rows are deleted with
  their ticket and their owner. They are not `ticket_events`: a comment can
  be edited and deleted, and history must not be.
- **Comments are cookie-only.** `GET`/`POST /tickets/{id}/comments` and
  `PATCH`/`DELETE /tickets/{id}/comments/{ticket_comment_id}` depend on the
  signed-in user, not on `require_scope`, so no API token reaches them and
  the MCP server has no comment tool. A comment on another user's ticket, or
  under the wrong ticket, is a `404`.
- **The body is plain text**, 1–10,000 characters after trimming outer
  whitespace, with inner line breaks kept. The page shows it with
  `white-space: pre-wrap` and never as HTML.
- **Edits are visible, not versioned.** An edit moves `updated_at`; the page
  marks the comment "edited". The previous text is not kept.
- **Every ticket carries `comment_count`**, counted by a correlated subquery
  in the same SELECT that loads the ticket, so board cards show it without a
  request per card.
- **`GET /tickets/{id}` returns `ancestors`** (`id`, `title`, `status`), root
  first, from one recursive query that follows only the owner's tickets.
  List responses do not; board cards build the part of the chain they have
  loaded.
- The detail page shows comments and history in one **Activity** stream,
  newest first, filterable to either kind.

## Consequences

- Easier: a subtask's full lineage shows no matter how many tickets the user
  has; notes live with the ticket and go away with it; ChatGPT cannot read
  or change notes the user may treat as private.
- Harder: ChatGPT cannot use comments as context when it reviews a ticket or
  plans a sprint; giving it access later needs a new scope (or a widening of
  `tickets:read`) and a new ADR.
- Harder: every query that loads a `Ticket` now runs the count subquery,
  including the stats and sprint queries that never use it. With one owner's
  tickets this is cheap, but it grows with comment volume.
- Harder: an edit loses the earlier text; an audit trail of comment edits
  would need a new table.
- Harder: Markdown would need a renderer and HTML sanitizing, and existing
  plain-text comments might render differently once it exists.
- Board cards still see only the chain inside the loaded page, so a card's
  lineage can be shorter than the detail page's.
- The downgrade of migration `0019` drops every comment.

## Alternatives considered

- **Store comments as a `commented` kind of `ticket_events`.** One stream
  for free, but events are append-only history; editing or deleting one
  would make history rewritable, and `changes` JSONB is a poor home for free
  text.
- **Expose comments under `tickets:read` / `tickets:write`.** Lets ChatGPT
  read context and log progress, but it silently widens what an existing
  token reaches, which ADR 0003 rules out, and notes may be more personal
  than ticket fields.
- **Markdown bodies.** Nicer formatting, at the cost of a dependency and an
  XSS surface for a single-user tool that hasn't needed it.
- **Send `ancestors` on every ticket in a list.** Cards would always show
  the full chain, but every list and mutation response would pay a recursive
  query, and the MCP tools would return more than they need.
- **Resolve lineage on the client from the loaded tickets** (the old
  behaviour). No backend change, but it breaks for anything outside the
  first page, which was the gap being fixed.
