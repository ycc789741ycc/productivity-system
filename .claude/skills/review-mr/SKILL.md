---
name: review-mr
description: Conduct a focused code review of the current branch's diff against the upstream develop branch and write the findings to a markdown file at .claude/reviews/<branch-name>.md. Use this skill whenever the user runs /review-mr, asks for a merge-request review, says "review my MR", "review my branch", "check what I'm about to push", or otherwise wants a written code review of pending changes against the team's develop branch — even when they don't explicitly say the word "skill". The review covers correctness/bugs, security, performance, API compatibility, and migration issues, flagging each finding with a file:line reference.
---

# review-mr

Produce a written code review of the current branch's diff against the team's develop branch and save it as a markdown file the user can read, share, or paste into their MR description.

## When this skill runs

The user has invoked `/review-mr` (or asked for an equivalent review). They want:

- A focused review of **only the diff** between the current branch and develop — not a whole-repo audit.
- A markdown file at `.claude/reviews/<branch-name>.md` they can read.
- Findings flagged with `file:line` references and a short explanation. **No code patches, no rewrite suggestions** — the user wants to decide the fix themselves.

## Procedure

### 1. Establish the diff base

The team's develop branch is hosted on the `upstream` remote when it exists, otherwise `origin`.

1. Run `git fetch upstream develop 2>/dev/null || git fetch origin develop` to make sure the local copy is current. If both fail, stop and tell the user — likely no network or no remote configured.
2. Pick the base ref:
   - If `git rev-parse --verify upstream/develop` succeeds → base = `upstream/develop`
   - Otherwise if `git rev-parse --verify origin/develop` succeeds → base = `origin/develop`
   - Otherwise stop and report the problem.
3. Determine the merge base so the review covers only this branch's commits, not changes that already landed on develop:
   ```
   MERGE_BASE=$(git merge-base HEAD <base-ref>)
   ```
4. Capture the current branch name: `git rev-parse --abbrev-ref HEAD`. Slashes are fine in the filename — `feature/DE-12994` becomes `.claude/reviews/feature/DE-12994.md` (create the subdirectory).

### 2. Collect the diff

Use these commands together — they give complementary views:

- `git diff --stat $MERGE_BASE...HEAD` — file-level summary, helps prioritize.
- `git diff $MERGE_BASE...HEAD` — the full unified diff to review.
- `git log --oneline $MERGE_BASE..HEAD` — commit list, for the review header.

Three dots (`...`) are deliberate: they show what this branch changed *relative to the merge base*, not unrelated develop activity.

### 3. Review the diff

Read the diff carefully and flag issues in these categories. Don't manufacture findings — if a category is clean, say so.

- **Correctness / bugs** — logic errors, off-by-one, null/None handling, wrong control flow, mishandled errors, race conditions, type mismatches, broken invariants, dead/unreachable code that hides bugs.
- **Security** — injection (SQL, shell, template), XSS, SSRF, path traversal, deserialization, broken auth/authz, missing input validation at trust boundaries, secrets/credentials in code, unsafe defaults, weak crypto, sensitive data leaked into logs or error messages.
- **Performance** — N+1 queries, missing indexes implied by new query patterns, unnecessary work in hot paths, blocking I/O on async paths, large in-memory loads, unbounded loops/recursion, accidentally quadratic algorithms.
- **API compatibility** — breaking changes to public function signatures, REST/GraphQL response shapes, request/response schemas, removed fields, changed enum values, altered status codes, broken backward compatibility for clients still on the old contract.
- **Migration issues** — irreversible DB migrations, destructive operations (drop column/table) without a backfill plan, missing default for new NOT NULL columns on existing rows, locking risks on large tables, forgotten data backfills, ordering hazards between code deploy and migration apply.

Skim **only the diff hunks**. Don't read full files. If a finding genuinely requires looking at one or two surrounding lines beyond the diff context, the diff already includes context — use it. Don't go off exploring the repo; that's outside this skill's scope.

### 4. Write the review file

Create `.claude/reviews/<branch-name>.md` (creating any needed subdirectories) using this exact structure:

```markdown
# Code review: <branch-name>

**Base:** <upstream/develop or origin/develop> (merge-base `<short-sha>`)
**Commits reviewed:** <N>
**Files changed:** <N> (+<additions> / -<deletions>)
**Generated:** <YYYY-MM-DD>

## Summary
<2-4 sentences: what this branch does, the overall risk level, and the headline concerns. No fluff.>

## Schema / relationship changes
<Include this section ONLY when the diff changes the shape of a persisted model, an API payload, or how two objects relate (see "When to include" below). Otherwise omit the section entirely — empty diagrams are noise.>

```mermaid
classDiagram
    class ChatRoom_before {
      +List~ObjectId~ allowed_user_ids
    }
    class ChatRoom_after {
      +List~AccessControlEntry~ access_control_list
    }
    class AccessControlEntry {
      +str user_id
      +UserPermission permission
    }
    ChatRoom_after --> "many" AccessControlEntry : embeds
```

<One or two sentences naming what changed and the practical implication — e.g. "ChatRoom now embeds richer ACL entries instead of a flat ObjectId list. Reads of un-migrated documents will fail Pydantic validation because the new ODM declares the field `required=True`.">

## Findings

### Correctness / bugs
- <severity-emoji> **[severity]** `path/to/file.py:123` — <one-line problem statement>. <one or two sentences of why it's wrong or what could go wrong>.

### Security
- ...

### Performance
- ...

### API compatibility
- ...

### Migration issues
- ...

## Clean areas
<Bullet list of categories with no findings, e.g. "No security issues found in this diff.">

## Commits
- `<sha>` <subject>
- ...
```

### When to include the Schema / relationship section

Include this section when the diff does any of these — they're the changes that are hardest to reason about from raw text and most often hide review-worthy issues:

- A persisted model field's **type or shape** changes (e.g. `List[str]` → `List[Object]`, `ObjectId` → `str`, scalar → embedded document, embedded → reference, nullable change).
- A field is **renamed**, **added**, or **removed** on a model that other code or stored documents still expect.
- The **relationship between two models** changes (one-to-one ↔ one-to-many, embedded ↔ referenced, new foreign key, removed foreign key, new join table).
- An **API request/response payload shape** changes in a way external clients would notice.
- A new **enum value** is added or removed on a persisted field.

Skip the section when the diff is purely behavioral (logic changes, formatting, dependency bumps, test additions, copy edits) — there's no relationship to draw and a contentless diagram is just noise.

### How to draw it

Prefer **Mermaid** because GitLab, GitHub, and most IDE markdown previews render it natively. Use the diagram type that best fits the change:

- **`classDiagram`** for field shape / type changes on a single model, or relationship changes between models. Show two boxes (`<Model>_before`, `<Model>_after`) for a single model that changed; or show the new structure with arrows when the change is structural.
- **`erDiagram`** when you want to emphasize cardinality (1-to-many, many-to-many) and foreign-key ownership across multiple entities.
- **`flowchart LR`** for API payload reshaping where it's clearer to show "old request → handler → old response" vs "new request → handler → new response".

If the change is small (a single renamed field, one added enum value), a **fenced before/after code block** is fine and is often clearer than a diagram. Don't force every shape change into Mermaid — pick the form that makes the change obvious in 5 seconds.

Keep diagrams **only as detailed as needed to show the change**. Don't list every field — list the fields that changed, plus enough surrounding context that a reader knows which model. Caption with one or two sentences naming the practical implication (data needing migration, clients that break, validation that will fail).

#### Mermaid syntax pitfalls — read this before writing the diagram

Mermaid's `classDiagram` parser is strict in non-obvious ways. These are the mistakes that produce a "Syntax error" in the rendered output and silently degrade the review:

- **Generics use tildes, not brackets.** Write `List~ObjectId~`, **never** `List[ObjectId]` or `List<ObjectId>`. Square and angle brackets break the lexer.
- **Attribute syntax is `+Type fieldName`, not `+fieldName: Type`.** Mermaid expects type-first; the colon form parses inconsistently across renderers (works in some, errors in GitLab/GitHub).
- **Never put `{}` inside an attribute line.** `{}` delimits the class body itself. To show enum members, declare a separate `class UserPermission` block with each value as its own line, or list them in the caption prose.
- **Avoid commas inside attribute names or types.** Commas in a class block can be parsed as separators.
- **Cardinality labels go in quotes**: `ChatRoom_after --> "many" AccessControlEntry : embeds`. Without quotes, multi-word labels break.
- **One change per direction.** Don't try to draw the entire schema. Two `_before`/`_after` boxes plus the new embedded/related class is usually enough.

If you need to show enum values, add a separate enum class and reference it:

```mermaid
classDiagram
    class ChatRoomVisibility_before {
      <<enumeration>>
      PRIVATE
      RESTRICTED
      TEAM
    }
    class ChatRoomVisibility_after {
      <<enumeration>>
      PRIVATE
      TEAM
    }
```

After writing the diagram, mentally re-parse it for `[`, `]`, `<`, `>`, `:` after a field name, and stray `{`/`}`. If any of those appear inside a class block other than the legitimate opening/closing braces, fix them before producing the file. A broken diagram is worse than no diagram.

Severity tags and their color indicators (always written together — emoji first, then bracketed tag, so the reader can scan by color *and* search by text):

| Emoji | Tag | Meaning |
|---|---|---|
| 🔴 | `[critical]` | Data loss, security hole, production breakage |
| 🟠 | `[major]` | Functional bug, breaking change without mitigation |
| 🟡 | `[minor]` | Correctness nit, small risk |
| ⚪ | `[nit]` | Very low priority — only include if it actually matters |

Always write the emoji *and* the bracketed tag together (e.g. `🔴 **[critical]**`). The emoji gives the reader an instant color cue when skimming the rendered markdown; the bracketed tag keeps the file searchable/greppable and survives viewers that don't render emoji. Don't pick one or the other — both are cheap, and they cover different reading modes.

Skip an entire category section if there are zero findings in it; mention it under "Clean areas" instead.

For each finding:
- Cite the **post-change** file path and line number from the new side of the diff (the `+` lines). **Always a concrete line number** — never a function name like `file.py:get_user`. If a finding genuinely covers several discontiguous spots in the same file (e.g. three endpoint handlers), either pick the most representative line or list each location separately as its own bullet, rather than collapsing them into one finding with a vague reference.
- Keep the explanation tight — one to three sentences. Say *what* is wrong and *why it matters*, not *how to fix*. The user wants to decide the fix.
- If a finding spans a contiguous range, write `file.py:120-135`.
- Don't restate the diff. Assume the reader can open the file.

### 5. Report back

Tell the user the review file path and give a one-sentence headline (e.g. "3 findings, 1 critical (SQL injection in `search.py:88`)"). Don't dump the full review into chat — they'll open the file.

## Why this shape

A few reasons this skill is structured the way it is:

- **Diff-only review** keeps the scope predictable. Reviewing entire files balloons context and produces noisy findings about pre-existing code that isn't part of this MR.
- **No suggested patches** is intentional — the user explicitly wants to flag-and-decide, not be handed fixes. Suggesting code makes the reviewer commit to a solution before the reader has weighed the problem.
- **Categorized findings with severity** lets the reader triage in seconds: skim the criticals, address them, come back for the rest.
- **A "Clean areas" section** matters because silence is ambiguous — explicitly noting "no security issues found in this diff" tells the reader you actually looked, rather than skipped the category.
- **Merge-base diff (`...`)** avoids attributing other people's changes on develop to this branch.

## Edge cases

- **Empty diff** (branch is up to date with develop): write a short review file noting there's nothing to review and stop.
- **Huge diff** (e.g. >2000 changed lines or >50 files): still review the diff, but call this out in the summary — large MRs are themselves a finding worth flagging, since they're harder to review safely.
- **Generated/vendored files** (lockfiles, autogenerated migrations boilerplate, minified assets): skip them in findings but mention in the summary that they were excluded.
- **Branch is develop itself**: stop and tell the user — there's nothing to compare against.
