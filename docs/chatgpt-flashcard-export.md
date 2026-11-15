# ChatGPT flashcard export

ChatGPT can save flashcards it writes in a conversation straight into your
productivity-system account. Why it is built this way: ADR 0003 (API tokens)
and ADR 0004 (the tunnel).

```text
ChatGPT ──► OpenAI ◄══ outbound HTTPS only ══ tunnel-client ─┐
                                                              │ compose network
                                  mcp-server ◄────────────────┘
                                      │ Bearer token: flashcards:create, flashcards:tags:read
                                      ▼
                                   backend ──► Postgres
```

Nothing here publishes a port or a public URL. ChatGPT sees two tools:

| Tool | What it does | Confirmation |
|---|---|---|
| `list_flashcard_tags` | Your existing tags, so new cards reuse them | No (read-only) |
| `create_flashcards` | Saves 1–50 cards, all or none | Yes, ChatGPT asks first |

## Before you start

- **Your ChatGPT plan must allow custom MCP connectors with write tools.**
  OpenAI documents write tools in developer mode as rolling out to Business,
  Enterprise and Edu plans. Check Settings → Apps → Advanced → Developer mode
  in ChatGPT. If only read-only tools are allowed, `create_flashcards` will not
  run.
- **You need an OpenAI Platform organization** whose tunnels can be linked to
  your ChatGPT workspace, with the Tunnels **Read + Manage** permission to
  create one and **Read + Use** for the runtime key.

## Set up (once per machine)

Each machine gets its own tunnel and token. Below is production
(`compute-m5pro-48gb`); for `local`, see the end.

1. **Create an API token.** In productivity-system, open Settings → API tokens.
   Name it (for example "ChatGPT export"), keep both scopes ticked, and create
   it. Copy the token; it is shown once.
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
7. **Try it.** Ask ChatGPT for a few flashcards on a topic and to export them.
   It should list your tags, show you the cards, ask to confirm, then report
   how many were created. They appear on the Flashcards page.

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
| A compromised MCP server or leaked `MCP_BACKEND_API_TOKEN` | The token can create flashcards and read tag names for one user, nothing else: every other route rejects tokens (ADR 0003). Revoke it in Settings. |
| A leaked `CONTROL_PLANE_API_KEY` | It can attach a client to the tunnel, not call the backend. Revoke it on the Platform and issue a new one. |
| ChatGPT writing cards you didn't want | `create_flashcards` is a write tool, so ChatGPT asks before calling it. Cards can be deleted afterwards. |
| Duplicate cards from retries | Content-derived idempotency key; the backend replays instead of re-creating. |
| Card contents in logs | The audit line records tool, outcome, latency, trace id and count only. |
| Another member of a linked ChatGPT workspace | Can call the tools as you. Link the tunnel only to a workspace you alone use. |

## Operations

- **Audit trail:** `make logs` and look for `"logger": "productivity_system_mcp.audit"`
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
