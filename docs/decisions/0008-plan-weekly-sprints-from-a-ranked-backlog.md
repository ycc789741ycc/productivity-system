# 0008. Work is planned in sprints pulled from one ranked backlog, sized by sprint history, and ChatGPT only proposes plans

**Status:** Accepted — 2026-11-22.

## Context

Tickets had a status, dates and (ADR 0006) a fixed-size estimate, and the
Progress page measured a week or month against a weekly capacity the owner
typed in. Nothing said *what to work on next* or *how much fits*: the owner
wanted a backlog to pull from, a timebox to commit to, and a capacity figure
learned from what they actually finished rather than what they hoped to.

They also wanted ChatGPT (ADR 0007) to help prioritise, taking into account
how heavy the coming week looks in their calendar, email and other tools.
That work is dynamic and lives outside this system, so it shouldn't be
baked into the forecast, and ChatGPT shouldn't rearrange the owner's
commitments on its own.

## Decision

- **Sprints are a new table, `sprints`**, owned per user, numbered 1, 2, …
  with status Planned → Active → Closed. A user has at most one Planned and
  one Active sprint (partial unique indexes); sprints never overlap. Each new
  sprint lasts `user_settings.sprint_length_weeks` weeks: **one week by
  default**, adjustable to 1–4 in Settings. A sprint keeps its length.
- **A ticket belongs to at most one sprint** through `tickets.sprint_id`
  (NULL = backlog, `ON DELETE SET NULL`). **One ranked list,
  `tickets.rank`,** orders both the backlog and each sprint; new tickets go
  to the bottom. The backlog is every open (Open or Doing), unarchived leaf
  ticket in no sprint or still in a closed one (a ticket reopened later).
  Parents with children are never planned, as in ADR 0006.
- **Starting a sprint snapshots** its committed hours and its forecast;
  **closing snapshots** its Done hours and **moves every unfinished ticket
  straight into the next sprint**, planning one that starts when this one
  ends if none is planned. Closing is the user's action; there is no
  scheduler, and the Sprint page says so once a sprint has ended.
- **The forecast comes from history**: the median of the Done hours of the
  last 3 closed sprints, each normalised to hours per week and scaled to the
  sprint being planned, with the lowest and highest as the likely range.
  With fewer than 3 closed sprints it falls back to the weekly capacity
  setting × sprint length; with neither, there is no forecast.
- **Capacity adjustments are per sprint and only on request.** A sprint can
  carry one adjustment in minutes (±100 h) with a note; it is added to that
  sprint's forecast and never changes history or later sprints. It is set
  only by the user, directly or by accepting it from a proposal.
- **ChatGPT proposes, the user applies.** `sprint_plan_proposals` stores an
  optional summary and adjustment and an ordered list of entries (an existing
  ticket or a new one, whether it should be in the sprint, short reasons). A
  new proposal replaces the pending one for that sprint. The user accepts
  the adjustment and any subset of entries; applying creates the accepted new
  tickets, sets sprint membership and puts the accepted tickets first in the
  ranked list.
- **Token reach (ADR 0003):** `GET /sprints/overview`, `GET /sprints`,
  `GET /sprints/{id}`, `GET /sprints/{id}/tickets`, `GET /backlog` and
  `GET /sprints/{id}/proposals/pending` take `tickets:read`;
  `POST /sprints/{id}/proposals` takes `tickets:write`. Creating, editing,
  starting and closing sprints, changing membership and order, and applying
  or dismissing a proposal are cookie-only. Two MCP tools,
  `get_sprint_planning` and `propose_sprint_plan`, expose exactly that.
- **ChatGPT's view of the week stays in ChatGPT.** Calendar and email are
  read through ChatGPT's own connectors; this system stores only the hours
  adjustment and the reasons ChatGPT writes.
- **Progress gains a Sprint period.** `GET /tickets/stats?sprint_id=` makes
  the plan that sprint's tickets instead of the due-date rule; the page then
  shows velocity per sprint and the next sprint's forecast in the same cards.

## Consequences

- **Easier.** The owner pulls a week's work against a number drawn from
  their own finished work, and unfinished work never silently drops out:
  it moves on, labelled as carried over.
- **Easier.** ChatGPT can weigh the owner's calendar, email and other tools
  without the backend integrating any of them, and nothing changes until the
  owner accepts it line by line.
- **Harder.** Two ways to count progress now coexist: Week and Month count a
  ticket in the period of its due date, Sprint counts it in its sprint. The
  same ticket can sit in different buckets depending on the view, and the
  Progress page footnote has to say which rule is in use.
- **Harder.** History is only as good as the closing discipline: a sprint
  left open past its end keeps the next one from starting and doesn't feed
  the forecast until the owner closes it. An automatic close would need a
  scheduler, which nothing here runs today.
- **Harder.** The forecast only counts estimated leaf tickets. Unestimated
  work done in a sprint is invisible to velocity, as in ADR 0006, which
  rewards estimating before pulling.
- **Harder.** Ranks are rewritten for every open ticket on each reorder or
  applied proposal. That is fine for one person's few hundred tickets and
  would need a gap-based scheme for much larger lists.
- **Harder.** Seven more routes accept a token, and a pending proposal is
  text ChatGPT wrote that the web app shows; it is rendered as text only.
- Downgrading migration 0017 drops sprints, ranks and proposals.

## Alternatives considered

- **Sprints as tickets with children (reuse the hierarchy).** Lost: a ticket
  can have one parent, and goals already use it; a ticket would have to
  choose between its goal and its sprint, and sprint fields (dates, snapshots,
  status) don't fit the ticket lifecycle.
- **Derive the sprint from `start_at`/`due_at`.** Lost: the timeline dates
  say when something is scheduled, not what was committed to; carry-over
  would mean rewriting dates the owner set on purpose.
- **Forecast as the mean of all past sprints, or committed instead of Done
  hours.** Lost: the mean drags in stale and outlier weeks, and committed
  hours measure hope. The last three medians react within a few weeks and
  ignore one odd sprint.
- **Always subtract calendar load from the forecast.** Lost (the owner's
  call): what makes a week heavy also comes from email and other tools, so
  the adjustment is asked for and judged each time rather than computed.
- **Let ChatGPT edit membership and order directly with `tickets:write`.**
  Lost: a plan is a commitment, ChatGPT's confirmation dialog is easy to
  click through, and one bad call would reshuffle the whole backlog. A
  reviewable proposal costs one table.
- **Send unfinished tickets back to the top of the backlog on close.** Lost
  (the owner's call): they asked for unfinished work to go straight into the
  next sprint.
