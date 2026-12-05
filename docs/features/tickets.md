# Tickets

The unit of work: something to do, with a status, a priority, a schedule and an optional parent.

## Who uses it

The owner, from the web app; ChatGPT, through the connector's ticket tools
([chatgpt-connector.md](chatgpt-connector.md)).

## Entry points

- Screens: `/tickets` (the board, [board-and-timeline.md](board-and-timeline.md)), `/tickets/:id`
  (detail: fields, children, lineage, research, activity), `/tickets/archive`.
- API: `/api/v1/tickets` and `/api/v1/tickets/{id}/comments`; shapes in the OpenAPI document at
  `/api/v1/docs`.

## What a ticket holds

A title (required), a Markdown description, a status, a priority (`Low` / `Medium` / `High`), a
`start_at` (defaults to now) and optional `due_at`, an optional estimate (½, 1, 2, 4, 8 or 16
hours), an optional parent, its sprint and rank ([sprints-and-backlog.md](sprints-and-backlog.md)),
and created, updated and resolved times.

## Rules and limits

- **Lifecycle.** Every ticket starts `Open`. `Open → Doing | Failed`, `Doing → Done | Failed |
  Open`. `Done` and `Failed` are terminal; reopening returns to `Open` and clears `resolved_at`.
  Each change is an explicit action, recorded in the ticket's history with who and when.
- **Hierarchy.** Tickets form a forest through `parent_id`. A parent must belong to the same owner
  and a cycle is refused. Deleting a parent makes its children roots. The detail page shows the
  whole lineage, root first (ADR 0010).
- **Comments.** Markdown notes on a ticket, editable and deletable, shown with the history in the
  Activity stream and deleted with the ticket. Browser only: no API token reaches them (ADR 0010).
- **Markdown.** Descriptions and comments are stored as Markdown source and rendered in the
  browser, never as raw HTML (ADR 0011). A `[text](material:<id>#<section>)` link in a description
  links that material to the ticket when saved ([knowledge-library.md](knowledge-library.md)).
- **Archive.** A ticket is archived when archived by hand, or when it has been `Done` or `Failed`
  for more than 7 days. The state is derived, so reopening un-archives it.
- **Delete** asks for confirmation and is browser only: ChatGPT can never delete a ticket (ADR
  0007).
