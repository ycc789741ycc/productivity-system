# 0009. ChatGPT plans learning maps and may grade open answers by rubric ticks; the user accepts, takes every test and has the last word on scores

**Status:** Accepted; its Draft stage amended by ADR 0013 (maps are active at once) — 2026-11-22.

## Context

The Learn section had flashcards only. The owner wanted to turn a goal they
talk through with ChatGPT ("I want to understand Postgres internals") into a
map of skills with prerequisites, learn it skill by skill, and prove each
skill with a short test before the next unlocks. Some questions are open
ended, and the owner wanted those graded either by themselves or by ChatGPT
through the MCP server (ADR 0007), not by a model the backend calls.

Two risks shaped the design. ChatGPT writes the map and the tests, so it
must not also be able to accept a map, take a test or have the final say on
a score: that would let it mark the owner's learning complete. And
self-grading is easy to fudge, so a score has to be tied to something more
concrete than a number typed in.

## Decision

- **A learning goal is a new component, `learning/`, with five tables:**
  `learning_goals` (Draft or Active), `learning_skills` with
  `learning_skill_prerequisites` (a DAG, cycles refused on write),
  `skill_questions` (each skill's current test) and `skill_attempts` with
  `skill_answers`. Each answer **copies its question** (prompt, options,
  correct option, rubric), so replacing a skill's test for a retake never
  rewrites earlier attempts.
- **ChatGPT saves a whole map in one call, as a Draft.** Only a Draft's map
  can be replaced. Accepting it is the owner's act and makes its starting
  skills Available.
- **Scoring is points, and an open answer's points are its rubric ticks.** A
  Choice question is worth 1 point. An Open question is worth 1 point per
  rubric item (1–6), and its score is always the number of items ticked,
  never a number entered on its own. An attempt passes at 70% of its points.
  If, at submission, full marks on every open answer still couldn't reach
  70%, the attempt fails at once and nothing is queued. Once answers are
  queued, the attempt waits until every open answer is scored, even after a
  low first score, so no queued answer is ever dropped unscored.
- **A skill's status is derived, never stored:** its latest attempt Passed →
  Completed, awaiting evaluation → Awaiting; otherwise Available when every
  prerequisite is Completed, else Locked. A skill whose prerequisite is
  awaiting evaluation stays Locked. Every goal in Draft is all Locked.
- **The owner chooses the grader once per test,** Self or ChatGPT. A ChatGPT
  score **counts at once**; the answer then waits in Evaluate until the
  owner confirms it or **overrides** it with different ticks and a required
  reason. ChatGPT's own ticks and feedback are kept unchanged beside the
  override. While ChatGPT is the grader its answers' rubrics are read-only
  to the owner; to grade them instead, the owner first switches the
  attempt to self-review, which takes its unscored answers out of
  ChatGPT's queue. Nothing gets stuck waiting on ChatGPT, and an answer
  never has two graders at once.
- **Token reach (ADR 0003), three new scopes:** `learn:read` (goals, a
  skill's test without answers, attempts), `learn:write` (create a Draft,
  replace a Draft's map, replace a skill's questions) and `learn:evaluate`
  (the evaluation queue, and posting a ChatGPT score). Accepting and
  deleting a goal, taking a test, switching an attempt to self-review,
  self-grading, confirming and overriding are cookie-only. The ChatGPT score route is **token-only**
  (`require_token_scope`): a signed-in browser can't post a score that
  claims to be ChatGPT's. Seven MCP tools expose exactly the token routes.
- **The skill tree is drawn by the app itself,** from a small layered-layout
  function (rank = longest prerequisite chain, rows ordered by their
  prerequisites' mean position) with SVG lines and hand-written pan and
  zoom. No graph library is added.

## Consequences

- **Easier.** The owner gets a map that unlocks as they prove each skill,
  and every score can be traced back to rubric ticks, by whom and why.
- **Easier.** ChatGPT does the planning and the grading where the owner
  asks it to, with nothing new in the backend calling a model.
- **Harder.** A ChatGPT score counts before the owner has looked at it: a
  generous grade unlocks the next skills until it is overridden, and an
  override can turn a pass back into a fail, re-locking skills that depend
  on it. The Evaluate badge exists to keep that window short.
- **Harder.** ChatGPT only grades when the owner asks it to in a
  conversation; there is no push or scheduler. An answer queued for ChatGPT
  waits indefinitely until then, which is why the owner can switch it to
  self-review.
- **Harder.** Retaking a Completed skill puts it back into evaluation while
  the new attempt waits, re-locking its dependents for that time.
- **Harder.** The hand-written tree layout is simple: it doesn't minimise
  crossings beyond one pass or route lines around nodes. Maps are meant to
  stay small (at most 50 skills); a much larger map would want a layout
  library.
- **Harder.** Ten more routes accept a token, and goals, questions, rubrics
  and feedback are text ChatGPT wrote that the web app shows; it is
  rendered as text only.
- Downgrading migration 0018 drops every goal, map, test and attempt.

## Alternatives considered

- **Backend calls a model to grade open answers.** Lost: it means a model
  key, cost and prompts in the backend, while the owner already has ChatGPT
  connected through the MCP server (ADR 0007) and asked for it there.
- **ChatGPT scores need the owner's confirmation before they count.** Lost:
  every open answer would wait twice, once for ChatGPT and again for the
  owner, before a skill unlocks. Counting at once with a reasoned override
  keeps learning moving and the owner in control.
- **Scores typed in as a number (0–4).** Lost: a number can disagree with
  the rubric, and self-grading becomes a gut feeling. Ticks make the score
  explain itself.
- **Let dependents unlock while a prerequisite awaits evaluation.** Lost:
  the owner could build on a skill they then fail; with self-grading always
  available, the wait is under their control.
- **React Flow with Dagre for the tree.** Lost for now: two runtime
  dependencies for one page of at most 50 nodes. The layout is a pure,
  unit-tested function, so swapping in a library later touches one
  component.
- **Grader chosen per question.** Lost: one choice per test is simpler to
  explain, and tests have one open question in practice.
