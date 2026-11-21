# 0006. Progress is measured in tickets and in fixed-size hour estimates, counted on leaf tickets in their due period

**Status:** Accepted — 2026-11-21.

## Context

The Progress page scores a week or a month: how much was planned, how much
was done, and how that compares with what one person can usually finish.
A ticket count alone treats a ten-minute errand and a two-day job as equal,
so tickets also get a size, and the user gets a weekly capacity in the same
unit.

Several choices decide what every number on that page means. Once a few
months of estimates and capacity exist, changing them silently rewrites the
user's history, so they are recorded here.

## Decision

- **Estimates are hours, in six fixed sizes**: ½, 1, 2, 4, 8 and 16 hours,
  stored as `tickets.estimate_minutes` (30, 60, 120, 240, 480 or 960; a check
  constraint enforces them). `NULL` means "not estimated" and is kept apart
  from zero: hours metrics count only estimated tickets, and the page shows
  how many planned tickets have an estimate.
- **Capacity is weekly estimated hours**, `user_settings.weekly_capacity_hours`
  (1–168, nullable). A period's capacity is that number × its days ÷ 7. The
  app suggests the **velocity**: the median estimated hours done per week
  over the last six full weeks, shown once three of them had estimated work
  done. It never assumes 40.
- **Only leaf tickets count** toward totals, load and velocity. A parent's
  progress is the roll-up of its direct children (Goals); its own estimate is
  never added on top.
- **A ticket belongs to the period holding its `due_at`**, or its `start_at`
  without one, and its whole estimate lands there. Planned = in the period
  and not resolved before it began. Periods are half-open `[start, end)`,
  sent by the browser as the UTC instants of its local midnights, so weeks
  run Monday to Sunday in the user's own time zone.
- **Done on the due day is on time.** A due date is stored as its midnight,
  so "on time" is `resolved_at < due_at + 1 day`.
- **Cycle time is first Doing → Done**, read from `ticket_events`; tickets
  without that history are left out of the median.
- **The stats are computed in Python from all of the user's tickets**
  (`tickets/stats.py`, pure; `tickets/stats_service.py` loads them in one
  query), not in SQL.

## Consequences

Easier:

- Estimating is one tap, and estimates add up into load, capacity and
  velocity without any mapping.
- Every rule lives in one pure module with unit tests, and the page, the
  capacity suggestion and any later report read the same numbers.
- Sums are honest: no work is counted twice through the hierarchy, and a
  week's plan doesn't change when a ticket's start date moves but its due
  date doesn't.

Harder:

- Estimated hours are not clock hours. The page has to say so, and a user
  who reads "22 h delivered" as a 22-hour week will misread it.
- A sixth or seventh size, or free-form hours, needs a migration of the check
  constraint and changes the meaning of past velocity.
- A multi-week ticket's whole estimate lands in its due week, so a long
  ticket makes one week look heavy and the weeks before look light. Splitting
  it into subtasks is the remedy, and the page can't do it for you.
- Estimating a parent while its children are unestimated shows nothing:
  parents never count.
- Reading every ticket per request is linear in the user's ticket count. That
  is fine for one person's tracker; tens of thousands of tickets would need
  the aggregation moved into SQL.
- Cycle time and "stuck" only work from when status history began (0015);
  earlier tickets count toward totals only.

## Alternatives considered

- **Story points (Fibonacci).** An abstract unit to learn and calibrate; its
  main benefit, consistent estimates across a team, doesn't apply to one
  person who already thinks in hours.
- **Any number of hours.** Invites "3.5 or 4?" and false precision; fixed
  sizes keep estimating fast and push big work into subtasks.
- **T-shirt sizes.** Can't be added into load or velocity without a hidden
  mapping to numbers.
- **Counting parents and children.** Counts the same work twice and makes
  totals depend on how deep the hierarchy is.
- **Spreading a ticket's estimate across the weeks it spans.** Fairer for long
  tickets, but needs a start and due date on every ticket and makes a week's
  totals change when dates move; due-week attribution is simpler to explain.
- **SQL aggregation.** Faster at scale, but spreads the rules across queries
  that need a database to test; not needed at one user's volume.
