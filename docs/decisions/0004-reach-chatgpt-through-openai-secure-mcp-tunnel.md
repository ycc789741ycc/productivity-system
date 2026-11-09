# 0004. ChatGPT reaches a flashcard-only MCP server through OpenAI's Secure MCP Tunnel

**Status:** Accepted — 2026-11-09.

## Context

Issue #7: ChatGPT should export flashcards it writes in a conversation into
this system. ChatGPT calls tools on remote MCP servers from OpenAI's cloud,
not from the user's device, and production runs on the operator's Mac behind
a home network (ADR 0001).

Three ways to connect were weighed:

- **A public tunnel** (Tailscale Funnel, Cloudflare Tunnel, ngrok): an
  outbound connection from the Mac, but it publishes a public hostname that
  anyone can call, and the MCP server's own authentication becomes the only
  boundary.
- **A gateway on a cloud server** (DigitalOcean) that reaches the Mac over
  Tailscale: keeps internet-facing code off the Mac, at the cost of a server to
  patch, monitor and pay for.
- **OpenAI's Secure MCP Tunnel** (released 2026): OpenAI's `tunnel-client`,
  run beside the MCP server, polls OpenAI over outbound HTTPS for queued MCP
  requests and returns the responses. There is no public URL at all; only
  ChatGPT workspaces linked to the tunnel can select it.

## Decision

- **Two new services run on each machine that serves ChatGPT,** both on the
  compose network and neither publishing a port:
  - `mcp-server` (`mcp-server/`, Python, MCP SDK 2.x): stateless Streamable
    HTTP at `/mcp`. It exposes two tools and nothing else:
    `create_flashcards` (a write; not marked read-only, so ChatGPT asks the
    user to confirm) and `list_flashcard_tags` (read-only).
  - `tunnel-client` (`tunnel-client/`): OpenAI's release binary at a pinned
    version and checksum, in an image built here. It forwards to
    `http://mcp-server:8000/mcp`.
- **`mcp-server` holds no business logic and no database access.** It calls
  the backend's HTTP API with a personal API token limited to
  `flashcards:create` and `flashcards:tags:read` (ADR 0003). It receives only
  its own three variables, never the whole `.env`.
- **The tunnel is the boundary between ChatGPT and `mcp-server`;** there is no
  OAuth on that hop. Only OpenAI can deliver a request, only for a workspace
  linked to the tunnel, and `tunnel-client` authenticates to OpenAI with a
  runtime key. `mcp-server` additionally accepts only the Host header it is
  called by.
- **Exports are all-or-nothing and safe to retry.** The backend's
  `POST /flashcards/batch` creates up to 50 cards in one transaction, keyed by
  an `Idempotency-Key`. `mcp-server` derives the key from the cards' content,
  so a retry (by ChatGPT, or after a timeout) replays the first result
  instead of creating duplicates.
- **Every tool call writes one audit line:** tool, outcome, latency, trace id
  and card count. Card text, tags and tokens are never logged.
- **Production runs both services; `local` runs them only on request**
  (`COMPOSE_PROFILES=chatgpt`), because each machine needs its own tunnel.

## Consequences

- **Easier.** Nothing about the Mac or the app becomes reachable from the
  internet. There is no hostname, certificate or firewall rule to manage, and
  no second server.
- **Easier.** The blast radius of a compromised MCP server is creating
  flashcards and reading tag names for one user.
- **Harder.** The feature depends on OpenAI's tunnel service and on
  `tunnel-client`, a new 0.0.x binary: an outage or breaking release stops
  exports. Upgrading means bumping the version, checksums and asset ids in
  `tunnel-client/Dockerfile`.
- **Harder.** It only works for ChatGPT accounts that allow custom MCP
  connectors with write tools and can link a tunnel. OpenAI documents write
  tools as rolling out to Business, Enterprise and Edu plans; a personal plan
  may not qualify. This could not be verified from here.
- **Harder.** Trust in the tunnel replaces authentication on the last hop.
  Anyone in a ChatGPT workspace linked to the tunnel can call the tools as the
  token's owner, so the tunnel must stay linked to the owner's workspace only.
- **Harder.** Identical cards always map to the same idempotency key, so
  re-exporting a deck that was exported before creates nothing, even if those
  cards were deleted in between. Edit a card slightly to export it again.
- `tunnel-client` is healthy only once connected to OpenAI, so on production
  a wrong tunnel id or key, or an OpenAI outage during a roll-out, fails
  `make start-app` while the rest of the app is already up.

## Alternatives considered

- **Public tunnel (Tailscale Funnel, Cloudflare Tunnel, ngrok).** Lost: a
  public hostname means the MCP server needs its own OAuth flow, which is the
  hardest part of the work, and any bug in it is internet-exposed.
- **DigitalOcean gateway over Tailscale.** Lost: a server to run for one
  low-traffic tool, and it still needs ChatGPT-facing authentication. Worth
  revisiting if more tools or applications are added.
- **MCP endpoint inside the backend.** Lost: puts the only code that handles
  ChatGPT's requests in the process that holds the database and every secret,
  and adds the MCP SDK to the backend's dependencies.
- **ChatGPT-supplied idempotency keys.** Lost: depends on the model producing
  and reusing a key correctly on retry. A content hash needs no cooperation.
