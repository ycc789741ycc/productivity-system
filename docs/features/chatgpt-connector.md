# ChatGPT connector

ChatGPT can work with your productivity-system account from a conversation:
look up and review your tickets, create and edit them, and save flashcards it
writes, plan learning maps and grade the open answers you ask it to, and
save the research it does with you as reading materials.
Why it is built this way: ADR 0003 (API tokens), ADR 0004 (the tunnel),
ADR 0007 (tickets), ADR 0008 (sprints), ADR 0009 (learning maps) and
ADR 0012 (reading materials).

```text
ChatGPT ──► OpenAI ◄══ outbound HTTPS only ══ tunnel-client ─┐
                                                              │ compose network
                                  mcp-server ◄────────────────┘
                                      │ Bearer token: tickets:read, tickets:write,
                                      │               learn:read, learn:write, learn:evaluate,
                                      │               knowledge:read, knowledge:write,
                                      │               flashcards:create, flashcards:tags:read
                                      ▼
                                   backend ──► Postgres
```

Nothing here publishes a port or a public URL. ChatGPT sees twenty-one tools:

| Tool | What it does | Confirmation |
|---|---|---|
| `list_tickets` | Your tickets, filtered by status, priority, archive state or title text; descriptions cut to 300 characters | No (read-only) |
| `get_ticket` | One ticket in full, with its last 50 history events and the reading materials linked to it or its parents | No (read-only) |
| `get_ticket_stats` | Progress over a period of up to 93 days, as on the Progress page | No (read-only) |
| `create_ticket` | A new ticket in Open, optionally nested, scheduled and estimated | Yes, ChatGPT asks first |
| `update_ticket` | Changes the given fields only; `null` clears description, parent, due date or estimate | Yes, ChatGPT asks first |
| `change_ticket_status` | Moves a ticket along Open → Doing → Done/Failed, or reopens it | Yes, ChatGPT asks first |
| `set_ticket_archived` | Archives or unarchives a ticket | Yes, ChatGPT asks first |
| `get_sprint_planning` | The active and planned sprint with their tickets, the ranked backlog, past sprints and the forecast (ADR 0008) | No (read-only) |
| `propose_sprint_plan` | Sends a proposed sprint plan (an optional one-sprint capacity adjustment and an ordered ticket list) for you to review under Backlog; changes nothing by itself | Yes, ChatGPT asks first |
| `list_learning_goals` | Your learning goals, with how many skills are completed, awaiting evaluation or available (ADR 0009) | No (read-only) |
| `get_learning_goal` | One goal's skill map: each skill's status, prerequisites, test size, attempts and best score | No (read-only) |
| `create_learning_map` | Saves a goal with its skills, prerequisites, reading lists (at least one material per skill) and tests, ready to learn at once under Learn > Goals; a question can cite the material section it draws on | Yes, ChatGPT asks first |
| `revise_learning_map` | Replaces a goal's whole map; refused once you've taken a test in it | Yes, ChatGPT asks first |
| `replace_skill_questions` | Writes a new test for one skill, e.g. for a retake; old attempts keep their questions | Yes, ChatGPT asks first |
| `list_pending_evaluations` | Open answers you asked ChatGPT to grade that nobody has scored yet | No (read-only) |
| `submit_evaluation` | Scores one open answer by ticking its rubric, with feedback; you can confirm or override it in Evaluate | Yes, ChatGPT asks first |
| `search_materials` | Your reading materials by text, tag or read state, with short excerpts | No (read-only) |
| `get_material` | One material in full, with its sections and the tickets, skills and test questions using it | No (read-only) |
| `save_material` | Saves research to your library: a Markdown body under `##` sections, sources and tags, optionally linked to tickets. It shows as unread, and is deleted with the first ticket it was saved for unless used elsewhere | Yes, ChatGPT asks first |
| `update_material` | Changes a material's title, body, sources or tags, from the version it last read: if you edited it since, nothing changes and ChatGPT reads it again. A changed body shows as updated | Yes, ChatGPT asks first |
| `list_flashcard_tags` | Your existing tags, so new cards reuse them | No (read-only) |
| `create_flashcards` | Saves 1–50 cards, all or none | Yes, ChatGPT asks first |

ChatGPT cannot delete a ticket: there is no tool for it, and the backend
refuses a token on its delete route. Archive instead, or delete in the web
app.

ChatGPT adds to your reading library and can update a material's content,
always from the version it last read, so it never overwrites your own edit.
Deleting, marking read and linking or unlinking by hand accept only a
signed-in browser. A ticket
description that links a material as `[text](material:<id>#<section>)` links
it to the ticket when saved. Charts and diagrams come through as Markdown
tables and Mermaid diagrams; images are not kept.

ChatGPT cannot commit you to a sprint either. A proposal waits under
Backlog → ChatGPT proposal until you apply the lines you want; starting,
closing and reordering sprints accept only a signed-in browser. To plan with
your calendar or email, enable those connectors in ChatGPT too and ask, for
example, "Plan my next sprint; check my calendar and Gmail for anything I owe
people." ChatGPT reads them on its side; only the hours adjustment and short
reasons reach this server.

## Before you start

- **Your ChatGPT plan must allow custom MCP connectors with write tools.**
  OpenAI documents write tools in developer mode as rolling out to Business,
  Enterprise and Edu plans. Check Settings → Apps → Advanced → Developer mode
  in ChatGPT. If only read-only tools are allowed, the read tools work but
  the ticket writes and `create_flashcards` will not run.
- **You need an OpenAI Platform organization** whose tunnels can be linked to
  your ChatGPT workspace, with the Tunnels **Read + Manage** permission to
  create one and **Read + Use** for the runtime key.

## Set up (once per machine)

Each machine gets its own tunnel and token. Below is production
(`compute-m5pro-48gb`); for `local`, see the end.

1. **Create an API token.** In productivity-system, open Settings → API tokens.
   Name it (for example "ChatGPT"), keep every scope ticked, and create
   it. Copy the token; it is shown once. Untick the ticket scopes for a
   flashcard-only connector, "Create and edit tickets" for a read-only one,
   the learning scopes to keep ChatGPT out of learning maps, or the
   reading-material scopes to keep it out of your library; the tools a
   token lacks the scope for fail with a message saying so.
2. **Create the tunnel.** At
   <https://platform.openai.com/settings/organization/tunnels>, create a
   tunnel and link it to your ChatGPT workspace. Note its id (`tunnel_…`).
3. **Create a runtime API key** at
   <https://platform.openai.com/settings/organization/api-keys>, for a
   principal with Tunnels Read + Use on that tunnel. Not an admin key.
4. **Fill in production's `.env`:**

   ```dotenv
   MCP_BACKEND_API_TOKEN=pst_…          # step 1
   CONTROL_PLANE_TUNNEL_ID=tunnel_…     # step 2
   CONTROL_PLANE_API_KEY=sk-…           # step 3
   ```

   `MCP_BACKEND_URL`, `MCP_ALLOWED_HOSTS` and `MCP_SERVER_URL` keep the values
   from `.env.example`. Run `make check-env`.
5. **Roll out** a release that contains this feature (`make roll-out`).
   `start-app` waits until `tunnel-client` is connected to OpenAI; a wrong
   tunnel id or key fails it here. `make logs` shows why.
6. **Add the connector in ChatGPT** while the stack is running: Settings →
   Apps (or Connectors) → add a custom MCP server, choose **Tunnel** as the
   connection, pick your tunnel, and choose no authentication.
7. **Try it.** Ask ChatGPT "what tickets am I working on?"; it should call
   `list_tickets` without asking. Then ask it to create a ticket: it should
   show what it will create and ask to confirm. For flashcards, ask for a few
   on a topic and to export them; it lists your tags, shows the cards, asks,
   then reports how many were created.

### Adding learning maps to an existing connector

A token made before learning maps holds no `learn:*` scope, so the seven
learning tools answer that the token was refused. Create a new token with
every scope, put it in `MCP_BACKEND_API_TOKEN`, run `make restart-mcp`,
revoke the old token, and refresh the connector in ChatGPT. Then try:
"Help me plan learning Postgres internals", and once you've taken a test
with ChatGPT as the grader, "Evaluate my pending Learn answers".

### Adding reading materials to an existing connector

A token made before reading materials holds no `knowledge:*` scope, so
`save_material`, `update_material`, `search_materials` and `get_material` answer that the token
was refused (and learning maps with reading lists can't reuse existing
materials). Create a new token with every scope, put it in
`MCP_BACKEND_API_TOKEN`, run `make restart-mcp`, revoke the old token, and
refresh the connector in ChatGPT. Then try: "Save what we found as a reading
material for the slow stats query ticket".

### Upgrading from the flashcard-only connector

A token made before tickets were added holds only the two flashcard scopes,
so every ticket tool answers that the token was refused. Create a new token
with all four scopes, put it in `MCP_BACKEND_API_TOKEN`, run
`make restart-mcp`, then revoke the old token. In ChatGPT, refresh the
connector (or remove and add it again) so it picks up the new tools and the
server's new name, `productivity-system`.

## Running it on `local`

The two services sit behind the `chatgpt` compose profile on `local`, so a
development checkout runs without a tunnel. To try the whole path, give
`local` its own tunnel and token (steps 1–4, in your local `.env`), then:

```sh
make build-app
COMPOSE_PROFILES=chatgpt make start-app
```

Or, with `make start-app` already running, add just these two to it:

```sh
make start-mcp
```

## Starting, stopping and restarting just these two

`make start-mcp`, `make stop-mcp` and `make restart-mcp` act on `mcp-server`
and `tunnel-client` only, on any machine, and leave the backend and frontend
running. The two join the app's compose project and network, so they reach
the backend as `backend:8000` as usual. The backend must already be up
(`make start-app`); these targets never start it, and fail with that hint if
it isn't. They also fail at once if any of the three secrets in `.env` is
blank.

- `start-mcp` waits until `tunnel-client` is connected to OpenAI.
- `restart-mcp` recreates both containers, so it picks up a changed
  `MCP_BACKEND_API_TOKEN`, `CONTROL_PLANE_TUNNEL_ID` or
  `CONTROL_PLANE_API_KEY` from `.env`.
- `stop-mcp` stops and removes both; ChatGPT then sees the tunnel as
  unreachable until you start them again.

Add a separate ChatGPT connector for the local tunnel, so a development stack
never answers your real one.

## Behaviour worth knowing

- **All or none.** If any card is invalid, nothing is saved, and ChatGPT is
  told which card and why.
- **Retries never duplicate.** The idempotency key is derived from the cards'
  content. Exporting exactly the same cards again creates nothing and reports
  the first export's cards. That holds even if you deleted those cards since:
  change a card slightly to export it again.
- **Limits:** 50 cards per export; front ≤ 500 characters, back ≤ 10,000;
  up to 20 tags per card, each ≤ 50 characters (lowercased).
- **When the Mac is off,** ChatGPT gets "productivity-system is unreachable"
  and can retry later; the retry is safe.

## Threat model

| Threat | What stops it |
|---|---|
| Someone on the internet calls the MCP server | It has no public address. Only OpenAI delivers requests, only for workspaces linked to the tunnel. |
| A compromised MCP server or leaked `MCP_BACKEND_API_TOKEN` | The token can read, create, edit, re-status and archive one user's tickets, create flashcards and read tag names, nothing else: it cannot delete tickets, and every other route rejects tokens (ADRs 0003, 0007). Revoke it in Settings; ticket history shows what changed. |
| A leaked `CONTROL_PLANE_API_KEY` | It can attach a client to the tunnel, not call the backend. Revoke it on the Platform and issue a new one. |
| ChatGPT writing cards or changing tickets you didn't want | Every write is a write tool, so ChatGPT asks before calling it. Ticket history records each change; cards can be deleted afterwards. |
| ChatGPT deleting tickets | Impossible: no tool, and the delete route accepts only a signed-in browser. |
| Duplicate cards from retries | Content-derived idempotency key; the backend replays instead of re-creating. |
| Duplicate tickets from retries | Not prevented, since same-titled tickets are legitimate. When a create fails as unreachable, ChatGPT is told to search for the title before retrying. |
| Card or ticket contents in logs | The audit line records tool, outcome, latency, trace id, count and, for edits, which field names changed; never a title, description or card text. |
| Another member of a linked ChatGPT workspace | Can call the tools as you. Link the tunnel only to a workspace you alone use. |

## Operations

- **Audit trail:** `make logs SERVICE=mcp-server` and look for `"logger": "productivity_system_mcp.audit"`
  lines; one per tool call, with `trace_id`, which the backend also receives
  as `X-Request-Id`.
- **Rotate the API token:** create a new one in Settings, put it in `.env`,
  `make restart-mcp`, then revoke the old one. Its "Last used"
  shows whether anything still uses it.
- **Rotate the runtime key:** create a new key on the Platform, update
  `CONTROL_PLANE_API_KEY`, `make restart-mcp`, revoke the old key.
- **Turn it off:** revoke the API token (immediate), or unlink the tunnel from
  the workspace. To stop the services, blank the three secrets and remove the
  two services from the machine's `deploy/<machine>/compose.app.yaml`.
- **Upgrade `tunnel-client`:** follow the comment at the top of
  `tunnel-client/Dockerfile` (version, checksums, asset ids), then roll out.
