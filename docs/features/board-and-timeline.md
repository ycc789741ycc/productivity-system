# Board and timeline

Two views of the same tickets: a Kanban board of the active sprint, and a Gantt timeline.

## Who uses it

The owner, to see and move today's work, and to see how work is scheduled over time.

## Entry points

- Screens: `/tickets` (board), `/tickets/timeline` (Gantt).
- API: `GET /api/v1/tickets?sprint_id=…` for the board, `sort=due` for the due-date order.

## Rules and limits

- **The board shows the active sprint**, one column per status. Dragging a card between columns is
  a status change, validated like any other ([tickets.md](tickets.md)). With no active sprint it
  links to sprint planning ([sprints-and-backlog.md](sprints-and-backlog.md)).
- Done tickets stay on the board past the archive cutoff while their sprint is active.
- **Sorting:** newest first, or by due date: open work overdue first, then soonest, then no due
  date, with Done and Failed newest first. The due-date order covers one page only.
- **The timeline** draws each ticket from `start_at` to `due_at`, with arrows from each parent to
  its children: a child belongs to, and follows, its parent.
