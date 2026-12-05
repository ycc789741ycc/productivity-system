# 0013. ChatGPT's learning maps are active at once; a map can be replaced until the user starts it

**Status:** Accepted — 2026-12-05. Amends ADR 0009 (its Draft stage).

## Context

ADR 0009 saved every learning map ChatGPT wrote as a Draft: its skills stayed
Locked until the user accepted the map in the app, and only a Draft's map could
be replaced. In practice the user already agrees to the map in the ChatGPT
conversation before it is saved, so the second review in the app is a step
with nothing to decide. Since then the user can also change a map in the app
(delete a skill or the goal), and every skill carries a reading list (ADR 0012).

## Decision

- **A new map is Active at once.** `POST /learning-goals` creates the goal
  Active with `accepted_at` set, so its starting skills are available
  straight away. ChatGPT still asks the user to agree to the map in the
  conversation before saving it.
- **The accept step is gone:** no `POST /learning-goals/{id}/accept`, no
  draft banner or "waiting for review" notice in the app. Migration 0022 makes
  every existing Draft Active. The `Draft` value stays in the database enum
  (Postgres can't drop one in place); nothing writes it.
- **A map can be replaced until the user starts it.** `PUT
  /learning-goals/{id}/map` (`revise_learning_map`) works on any goal with no
  attempt on any of its skills, and is refused (409) after the first one, so
  replacing a map never deletes an attempt. After that ChatGPT writes a fresh
  test per skill (`replace_skill_questions`), and the user changes the map
  itself in the app.
- Everything else in ADR 0009 stands: taking tests, deleting goals and
  skills, self-grading and confirming or overriding a score stay cookie-only.

## Consequences

- Easier: a map is usable the moment ChatGPT saves it.
- Harder: a map the user didn't want is now live until they delete it,
  rather than a Draft they never accept. Deleting the goal also deletes the
  reading written for it (ADR 0012).
- Harder: ChatGPT can't rework a map once the user has taken a test in it;
  the user deletes skills or the goal and asks for a new one.
