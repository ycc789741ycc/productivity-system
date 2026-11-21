# 0005. The news module is removed; its AI plumbing moves to `ai/` under the old `news_ai_*` names

**Status:** Accepted — 2026-11-21.

## Context

The news module (subscriptions polled on a schedule, AI-summarized posts and a
cross-subscription digest) gets little use, and it is the heaviest part of the
backend. It brings an in-process APScheduler that pins the backend to a single
instance, an SSRF-guarded fetcher for user-supplied URLs, an HTML parsing
stack (BeautifulSoup, lxml, readability-lxml) and three tables.

Flashcard "Generate answer" and the Settings page AI section grew on top of
news code. They use its model registry, live model catalog and credential
probe (`news/summarizer/{models,catalog,validate}.py`), and the per-user AI
configuration whose columns, API fields and env var carry a `news_ai_` prefix
(`news_ai_enabled`, `news_ai_provider`, `news_ai_model`, `news_ai_base_url`,
`NEWS_AI_PROVIDER`).

## Decision

- **News is removed end to end**: the backend package, the `/api/v1/news`
  routes, the scheduler and its settings (`NEWS_HTTP_*`, `NEWS_FETCH_*`,
  `NEWS_SCHEDULER_ENABLED`), the frontend pages and nav link, and the
  dependencies only it used.
- **Migration `0014_drop_news` drops its data**: `news_subscriptions`,
  `news_posts`, `news_digests` and `user_settings.digest_prompt`. Its
  downgrade recreates the empty schema but not the data.
- **The shared AI code moves to `productivity_system/ai/`**: `models`,
  `catalog`, `validate`, plus `ResolvedAIConfig` (`ai/config.py`) and the
  `ModelCatalogCache` table class (`ai/catalog_cache.py`), so `ai` no longer
  imports `user_settings` and the two packages don't form an import cycle.
- **The `news_ai_*` names stay** in the database, the settings API, the
  frontend types and `NEWS_AI_PROVIDER`. They now configure flashcard answer
  generation.

## Consequences

- Easier: the backend has no background jobs or outbound fetches of
  user-supplied URLs, so it no longer carries an SSRF surface and could run as
  more than one replica. It has four fewer runtime dependencies and less code
  to maintain.
- Easier: the roll-out needs no `.env` change and no column rename, and the
  settings API contract is unchanged except that `digest_prompt` is gone.
- Harder: anyone with news data in production loses it when this release's
  migration runs. Getting it back means restoring a database backup, because
  `roll-out` refuses to roll back past a migration.
- Harder: the names now mislead. A reader sees `news_ai_provider` configure
  flashcards and has to find this record to learn why. A later rename has to
  change a column, an API field and an env var together, with a coordinated
  `.env` update on production.

## Alternatives considered

- **Rename `news_ai_*` to `ai_*` in the same change.** Lost because it makes
  the roll-out larger (column renames, an API contract change and a
  production `.env` edit) in a change whose aim is removal. It is still open
  as a separate change.
- **Remove AI as well** (flashcard answer generation, the Settings AI
  section, `user_settings`, the model catalog). Lost because flashcards are
  in use and generating answers is part of that flow.
- **Keep the tables and remove only the code.** Lost because it leaves
  orphan tables and a dead `digest_prompt` column that nothing reads, which
  the next reader would have to work out are safe to delete.
