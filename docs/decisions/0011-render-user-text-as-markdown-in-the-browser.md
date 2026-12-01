# 0011. Ticket descriptions, comments and flashcards are stored as Markdown source and rendered safely in the browser

**Status:** Accepted — 2026-12-01.

## Context

Ticket descriptions, ticket comments and flashcard fronts and backs were
plain text. Steps, checklists, code snippets and short tables were
unreadable: line breaks collapsed in descriptions and flashcard answers, and
nothing could be emphasised. The text is written by its owner in the app and
by ChatGPT through the MCP server (ADRs 0004, 0007), and it is read in the
app and by ChatGPT.

ADR 0010 made comment bodies plain text shown with `white-space: pre-wrap`.
This record replaces that one display rule. The rest of ADR 0010 still stands.

## Decision

- **The stored text is the Markdown source**, unchanged. There is no new
  column, format flag or migration, and the API returns exactly what was
  saved. Text written earlier is valid Markdown and still reads as it did.
- **The frontend renders it with `react-markdown` + `remark-gfm`**
  (GitHub-flavoured: tables, task lists, strikethrough, autolinks) and
  **`remark-breaks`**, so a single newline stays a line break as it did in
  plain text. One shared component, `frontend/src/markdown/Markdown.tsx`,
  renders all of it:
  ticket descriptions on the detail page, comments in Activity, and both
  flashcard sides on the review page.
- **Raw HTML is never rendered** (no `rehype-raw`) and unsafe URL protocols
  such as `javascript:` are dropped by react-markdown's default URL
  transform. Nothing goes through `dangerouslySetInnerHTML`. Links open in a
  new tab with `rel="noopener noreferrer"`. **Images are not loaded**; they
  show as their alt text, so a card cannot pull a third-party URL (tracking)
  and attachments stay out of scope.
- **Compact places show plain text** from `getPlainText()` (an mdast walk):
  board-card excerpts, flashcard library rows, and labels and confirm
  dialogs built from a card's front.
- **Editing stays a textarea**, with a Write / Preview toggle on ticket
  descriptions and flashcard backs. In Quick Add the back becomes a textarea:
  Enter adds a line and ⌘/Ctrl+Enter adds the card.
- **ChatGPT is told about the format** through the MCP tool schemas
  (`description` on create/update_ticket, `front`/`back` on
  create_flashcards). The in-app AI answer drafter is asked for light
  Markdown (bold, code, lists), still with no headers.

## Consequences

- Easier: structured notes, checklists and code in tickets and cards,
  with no backend or data change, and anything already saved keeps working.
- Easier: one renderer and one stylesheet (`.markdown`) for all user text,
  so a later surface (learning tests) can adopt it in a line.
- Harder: the production bundle grows by about 52 KB gzipped (164.5 →
  216.5 KB). The parser is also on the board path (excerpts), so lazy-loading
  it would need care.
- Harder: anything that consumes the raw text sees Markdown syntax: the MCP
  list tools truncate descriptions at 300 characters and can cut through a
  construct, and a future search would match `**` and `#`.
- Harder: security now depends on react-markdown's defaults. Adding
  `rehype-raw`, an `img` renderer or a custom `urlTransform` reopens XSS or
  tracking and needs a new ADR.
- Harder: Markdown is a loose format. What renders is whatever
  react-markdown, remark-gfm and remark-breaks do, which can differ from
  ChatGPT's or GitHub's rendering in edge cases.

## Alternatives considered

- **`marked` (or `markdown-it`) + DOMPurify, inserted with
  `dangerouslySetInnerHTML`.** Lost: safety would rest on keeping a sanitizer
  configured and up to date. react-markdown builds React elements and never
  parses HTML.
- **Render on the server and store HTML next to the source.** Lost: it needs a
  migration and a backfill, and it puts stored HTML (an XSS surface) in every
  API response and every ChatGPT tool result.
- **A rich-text (WYSIWYG) editor storing JSON.** Lost: a much heavier
  dependency, a format ChatGPT cannot write naturally, and a migration of all
  existing text.
- **Strict CommonMark without `remark-breaks`.** Lost: every existing
  multi-line description, comment and answer would collapse into one
  paragraph.
