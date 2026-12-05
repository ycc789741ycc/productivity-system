# Sprints and backlog

Work is planned in timeboxed sprints pulled from one ranked backlog, sized by what past sprints
actually finished (ADR 0008).

## Who uses it

The owner plans and runs sprints. ChatGPT can read the plan and propose one, which changes nothing
until the owner applies it.

## Entry points

- Screens: `/backlog` (rank and pull tickets), `/backlog/proposal` (review ChatGPT's proposal),
  `/sprint` (the planned and active sprint, start and close).
- API: `/api/v1/sprints`, `/api/v1/backlog`, `/api/v1/sprint-proposals`.
- ChatGPT: `get_sprint_planning`, `propose_sprint_plan` ([chatgpt-connector.md](chatgpt-connector.md)).

## Rules and limits

- A sprint lasts one week by default, 1–4 in Settings; a sprint already planned keeps its length.
- At most one sprint is Planned and one Active at a time.
- A ticket with no sprint is in the backlog. Backlog and sprint are ordered by `rank`; a new ticket
  goes last.
- **Closing a sprint** moves its unfinished tickets straight into the next sprint.
- **The forecast** is the median of Done hours over the last three closed sprints.
- **A proposal** carries an optional capacity adjustment for one sprint and an ordered ticket list.
  The owner applies the lines they want. Starting and closing sprints, membership, order and
  applying a proposal are browser only.
