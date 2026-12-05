# Progress

A review of a week, a month or a sprint: what was finished, in tickets and in estimated hours,
against the owner's weekly capacity (ADR 0006).

## Who uses it

The owner, at the end of a period; ChatGPT reads the same numbers with `get_ticket_stats`.

## Entry points

- Screen: `/progress`.
- API: `GET /api/v1/tickets/stats` (a period, or `sprint_id` for a sprint).

## Rules and limits

- Counts are made on leaf tickets, in the period their due date falls in, so a parent and its
  children are not counted twice.
- Hours come from the fixed estimates (½–16 hours). A ticket with no estimate counts as a ticket
  but adds no hours.
- Capacity is `weekly_capacity_hours` from Settings, scaled to the period.
- **Due-date slip:** for Done tickets, how many days past the end of the due day they finished.
  Failed tickets do not count.
- A period can be up to 93 days.
