# Settings and API tokens

Per-user preferences, and the personal tokens programs use instead of a browser session (ADR 0003).

## Who uses it

The owner, from the Settings page.

## Entry points

- Screen: `/settings`.
- API: `/api/v1/user/settings` (read, change, and `POST /models` to list a provider's models),
  `/api/v1/api-tokens` (create, list, revoke).

## Rules and limits

- **AI:** a master switch, a provider, a model and an API key (and a base URL for a self-hosted
  vLLM). Each falls back to the server's `.env` default when unset. The key is encrypted at rest
  with `SETTINGS_ENCRYPTION_KEY` and only its last four characters are ever shown. The model list
  comes from the provider, cached for 24 hours, and falls back to a built-in list, so it is never
  empty. The settings keep their historical `news_ai_*` names (ADR 0005).
- **Planning:** `weekly_capacity_hours` ([progress.md](progress.md)) and the sprint length, 1–4
  weeks ([sprints-and-backlog.md](sprints-and-backlog.md)).
- **API tokens** carry scopes (`tickets:read`, `tickets:write`, `learn:*`, `knowledge:*`,
  `flashcards:*`). The secret is shown once, at creation. A route accepts a token only if it asks
  for one of its scopes; everything else stays browser only. The ChatGPT connector is the token's
  main user ([chatgpt-connector.md](chatgpt-connector.md)).
