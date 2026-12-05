# Learning maps

A learning goal broken into a map of skills: a graph of prerequisites, each skill with a short test
and a reading list (ADRs 0009, 0012, 0013).

## Who uses it

The owner learns and takes every test. ChatGPT turns a goal discussed in conversation into a map,
can rewrite a skill's test, and can score open answers the owner sends it.

## Entry points

- Screens: `/learn` (goals), `/learn/goals/:id` (the map and each skill's panel),
  `/learn/skills/:id/test` (take a test), `/learn/evaluate` (score open answers).
- API: `/api/v1/learning-goals`, `/learning-skills`, `/learning-attempts`, `/learning-answers`,
  `/learning-evaluations`.
- ChatGPT: the learning tools in [chatgpt-connector.md](chatgpt-connector.md).

## Rules and limits

- **A map is active as soon as it is saved:** there is no draft to accept. ChatGPT can replace the
  whole map until the owner's first attempt in it (ADR 0013).
- **Skill status is derived, never stored:** Locked, Available, Awaiting evaluation or Completed,
  from the latest attempt and the prerequisites. A skill unlocks when every prerequisite has passed
  at 70%.
- **Open answers are scored by rubric ticks,** by the owner or by ChatGPT. The owner can confirm or
  override a ChatGPT score, and can take an attempt back from ChatGPT to self-review.
- **Every skill has a reading list** of at least one material, editable in the skill panel. A
  question can cite the material section it draws on; the citation is copied onto the question and
  its answers, so a later edit to the material does not change what was asked.
- Deleting a goal, deleting a skill (never a goal's last), taking a test, self-grading and
  confirming or overriding a score are browser only. A material created by a goal's map is deleted
  with the goal unless something else uses it.
