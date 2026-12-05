# 0012. Reading materials live in one library, linked to tickets and learning skills; ChatGPT saves them directly and test questions cite them

**Status:** Accepted — 2026-12-05.

## Context

Research for a ticket happens in ChatGPT conversations and on the web, then
gets lost: nothing in the app holds "what I read to do this". Learning maps
(ADR 0009) give a skill a test but nothing to read before it, so a failed
attempt can't say what to review. The owner wants:

- to keep research and reading as material that both Work and Learn reach;
- ChatGPT to save its findings straight into the app, without a review step;
- read tracking, so a ticket or skill shows what is still unread;
- a test question to point at the section it draws on, and that pointer to
  survive later edits of the material.

ChatGPT also writes diagrams and charts. Images can't come along (ADR 0011
doesn't load them, and attachments are out of scope), but tables and Mermaid
are text.

## Decision

- **A material** (`materials`) belongs to one owner: a title, an optional
  Markdown body (ADR 0011), up to 20 http(s) **sources** `{url, title}`
  (JSONB, in order), lowercase **tags**, its **origin** (`ChatGPT` or `Owner`,
  set by the server from whether the request carried an API token, never sent
  by the client), `read_at` and `body_updated_at`. Read state is derived:
  *unread* (never read), *read*, or *updated* (body or title changed after
  `read_at`). Marking read doesn't move a material in the library: only edits
  set `updated_at`.
- **Links are many-to-many.** `ticket_materials` (with `linked_by`) and
  `skill_materials` (with a reading-order `position`). Deleting a ticket,
  skill or material deletes only the link. A ticket also **inherits its
  ancestors' materials** (nearest parent first, own links win), so research
  linked to a project reaches every subtask.
- **A material can belong to what it was created for.** One saved for a
  ticket (the first of its `ticket_ids`, from ChatGPT or from New material on
  the ticket's Research) records that ticket; one a learning map writes
  records the goal. Deleting that ticket or goal deletes it too, **unless it
  is used elsewhere** (linked to another ticket, or read by another goal's
  skill): then it stays in the library and the pointer is cleared (FK
  `SET NULL`). Materials added from the library page, or reused by id, belong
  to nothing and are never deleted that way. Deleting one skill keeps the
  goal's materials. The other way round, the
  library filters by project (a ticket and all its subtasks) or by learning
  goal or skill.
- **A description can reference a material** as `[text](material:<id>)` or
  `[text](material:<id>#<section>)`. Saving a description (from the app or
  ChatGPT) links every referenced material the owner owns. Removing the
  reference keeps the link; unlinking is explicit.
- **Sections are headings.** Each ATX heading in a body starts a section; its
  slug (lowercase words joined by hyphens, any script, `-1`, `-2` for
  repeats) is computed by `backend/.../knowledge/sections.py` and mirrored in
  `frontend/src/knowledge/sections.ts`, which gives the rendered heading that
  id. The two must change together.
- **A learning map carries reading lists.** Each skill lists 1 to 10
  materials, existing ones by id or new ones written out: a map with a skill
  that has nothing to read is refused (422), so every test has references to
  study. The owner can add or remove a skill's materials in the skill panel
  (maps saved before this rule may start empty). A question may
  cite one of them by its index in the list plus an optional section (slug or
  heading words). The server resolves it to a **snapshot**
  `{material_id, material_title, section, section_title, excerpt}` stored on
  the question and copied to each answer when an attempt is made, like the
  question text itself (ADR 0009). A missed answer links back to it; a later
  edit or delete of the material doesn't change what the attempt shows. A
  citation to a section that doesn't exist rejects the whole map (422) with
  the sections there are.
- **Token reach (ADR 0003).** New scopes `knowledge:read` (list, search,
  read) and `knowledge:write` (create, with optional ticket links, and edit
  a material's content). A ticket's material list (`GET
  /tickets/{id}/materials`, titles only, no bodies) takes `tickets:read`, so
  `get_ticket` shows it. Deleting, read state and linking or unlinking by
  hand stay **cookie-only**: ChatGPT adds to the library and keeps its
  content up to date, but never removes from it or reorganises it.
- **ChatGPT edits content from the version it read.** `PATCH
  /materials/{id}` takes `knowledge:write`, for the title, body, sources and
  tags (each replaced whole). With a token it must carry
  `expected_updated_at`, the `updated_at` ChatGPT last read; if the material
  changed since, it is refused (409) and ChatGPT reads it again, so it never
  overwrites the user's edit. The app's edit form sends it too, so saving
  over ChatGPT's newer edit is refused, not silently lost. A changed body
  shows as updated since read. The library deletes in bulk too
  (`POST /materials/bulk-delete`, up to 100 ids, only those on screen),
  cookie-only like the rest; ids that aren't the caller's are skipped.
- **ChatGPT tools.** `save_material`, `update_material`, `search_materials`
  and `get_material`;
  `create_learning_map` / `revise_learning_map` / `replace_skill_questions`
  accept reading lists and citations. The instructions steer bodies to `##`
  sections, sources for every summary, reuse over near-duplicates, and visuals
  as Markdown tables or ```mermaid blocks. A saved body with image links gets
  a note in the tool result.
- **Rendering, amending ADR 0011.** The shared `Markdown` component now has a
  custom `urlTransform`: it passes `material:` URLs through and hands every
  other URL to react-markdown's default (which still drops `javascript:` and
  the like). A `material:` link only ever becomes an in-app link to
  `/knowledge/<id>#<slug>`; a malformed one renders as text. A ```mermaid
  code block is drawn by **Mermaid**, loaded on demand, with
  `securityLevel: "strict"` and SVG-only labels (`htmlLabels: false`). The
  SVG is shown as an `<img>` from a `data:` URL, never inserted into the
  page, so nothing in it can run or load other resources; until it's drawn,
  or if it doesn't parse, the source shows as code. Raw HTML and images stay
  off.

## Consequences

- Easier: research reaches the tickets and skills it serves, inherited down
  the ticket tree, with unread counts in the nav, on tickets and on skills.
- Easier: a failed test points at the exact section to review, and the
  pointer can't drift or break when the material changes.
- Easier: ChatGPT diagrams survive as Mermaid and tables, with no attachment
  storage.
- Harder: Mermaid adds about 1.5 MB of lazily loaded chunks to the build (not
  to the initial bundle, which grows about 7 KB gzipped for the new pages).
  A diagram draws a moment after the page.
- Harder: ChatGPT can rewrite a material's body. The version check keeps it
  from overwriting a newer edit, but not from a poor rewrite the user agreed
  to; there is no history to roll back to. A rewrite that drops a heading
  a test cites leaves that citation's link pointing nowhere (its excerpt
  stays).
- Harder: two implementations of the slug rule. A drift breaks section links
  and citation anchors (not data); both sides test the same cases.
- Harder: ChatGPT saving without review means the library can collect noise.
  Unread badges surface it, and the owner can edit or delete anything; the
  token can't.
- Any further change to `urlTransform`, or rendering SVG inline, needs a new
  ADR.
