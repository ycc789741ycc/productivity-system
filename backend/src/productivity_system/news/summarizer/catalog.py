"""Live model-catalog fetcher with a 24h per-user DB cache.

Both Anthropic and OpenAI expose ``/models`` listing endpoints. We query
them with the user's own API key, store the result in
``model_catalog_cache``, and serve subsequent reads from cache until the
TTL expires (then refresh on the next read). On any fetch failure we
fall back to the hardcoded registry in ``models.py`` so the dropdown
still has options even when the provider is unreachable or the key is
revoked.

This module deliberately does **not** spin up a background scheduler —
the refresh fires lazily when ``get_settings_view`` is called. That
keeps the design per-user and on-demand: a user who never opens the
settings page never triggers an outbound call.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.news.summarizer.models import MODELS_BY_PROVIDER
from productivity_system.user_settings.models import ModelCatalogCache

logger = logging.getLogger(__name__)

CACHE_TTL = timedelta(hours=24)
_FETCH_TIMEOUT_SECONDS = 8.0

# OpenAI's ``/models`` endpoint returns embeddings, whisper, tts, dall-e,
# moderation, etc. alongside chat-completion models. We only want models
# the summarizer can actually call, so filter by id prefix. ``o1``/``o3``
# reasoning models are also chat-completion compatible.
_OPENAI_CHAT_PREFIXES: tuple[str, ...] = ("gpt-", "chatgpt-", "o1", "o3", "o4")


async def _fetch_claude_models(api_key: str) -> list[str] | None:
    """Return live Claude model IDs, or ``None`` if the call fails."""
    try:
        from anthropic import (
            APIConnectionError,
            APIStatusError,
            AsyncAnthropic,
            AuthenticationError,
        )
    except ImportError:
        return None

    client = AsyncAnthropic(api_key=api_key, timeout=_FETCH_TIMEOUT_SECONDS)
    ids: list[str] = []
    try:
        # ``models.list`` paginates; iterate to collect every page.
        async for model in client.models.list():
            model_id = getattr(model, "id", None)
            if isinstance(model_id, str) and model_id:
                ids.append(model_id)
    except (AuthenticationError, APIStatusError, APIConnectionError) as exc:
        logger.info("claude model-list fetch failed: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001 - SDK can raise unexpected types; cache fallback
        logger.warning("claude model-list fetch failed unexpectedly: %s", exc)
        return None
    return ids


async def _fetch_openai_models(api_key: str) -> list[str] | None:
    """Return live OpenAI chat-completion model IDs, or ``None`` on failure."""
    try:
        from openai import (
            APIConnectionError,
            APIStatusError,
            AsyncOpenAI,
            AuthenticationError,
        )
    except ImportError:
        return None

    client = AsyncOpenAI(api_key=api_key, timeout=_FETCH_TIMEOUT_SECONDS)
    ids: list[str] = []
    try:
        page = await client.models.list()
        for model in page.data:
            model_id = getattr(model, "id", None)
            if not isinstance(model_id, str) or not model_id:
                continue
            if model_id.startswith(_OPENAI_CHAT_PREFIXES):
                ids.append(model_id)
    except (AuthenticationError, APIStatusError, APIConnectionError) as exc:
        logger.info("openai model-list fetch failed: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001 - SDK can raise unexpected types; cache fallback
        logger.warning("openai model-list fetch failed unexpectedly: %s", exc)
        return None
    # OpenAI returns models in arbitrary order; sort newest-looking first
    # so the recommended default sits near the top of the dropdown.
    return sorted(set(ids), reverse=True)


async def _fetch_live(provider: str, api_key: str) -> list[str] | None:
    if provider == "claude":
        return await _fetch_claude_models(api_key)
    if provider == "openai":
        return await _fetch_openai_models(api_key)
    return None


def _fallback(provider: str) -> list[str]:
    return list(MODELS_BY_PROVIDER.get(provider, ()))


def _is_fresh(fetched_at: datetime) -> bool:
    # Stored timestamps are timezone-aware (server_default=now()); compare
    # in UTC to avoid naive/aware mismatches.
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - fetched_at < CACHE_TTL


async def get_models_for_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    provider: str,
    api_key: str | None,
) -> list[str]:
    """Return a model list for ``(user, provider)``.

    Cache hit (fresh): return the stored list.
    Cache miss / stale: fetch live with ``api_key`` and upsert.
    Live fetch failure or no key: serve the last cached value if any,
    otherwise the hardcoded registry. The dropdown is never empty for a
    supported provider — that would lock the user out of changing the
    setting after a transient outage.
    """
    if provider not in MODELS_BY_PROVIDER:
        return []

    cached: ModelCatalogCache | None = await db.get(ModelCatalogCache, (user_id, provider))
    if cached is not None and _is_fresh(cached.fetched_at):
        return list(cached.model_ids)

    if api_key:
        live = await _fetch_live(provider, api_key)
        if live is not None and live:
            if cached is None:
                cached = ModelCatalogCache(
                    user_id=user_id,
                    provider=provider,
                    model_ids=live,
                    fetched_at=datetime.now(UTC),
                )
                db.add(cached)
            else:
                cached.model_ids = live
                cached.fetched_at = datetime.now(UTC)
            await db.flush()
            return list(live)

    if cached is not None:
        return list(cached.model_ids)
    return _fallback(provider)


async def get_models_by_provider(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    keyed_provider: str | None,
    api_key: str | None,
) -> dict[str, list[str]]:
    """Build the ``available_models`` map for ``UserSettingsRead``.

    Only the provider matching the user's currently-stored API key gets
    a live/cached lookup; the other providers fall back to the hardcoded
    registry, since we have no key to query their catalog with. Existing
    cache rows for non-matching providers are still served when fresh —
    e.g. the user previously had an OpenAI key, switched to Claude, and
    we keep their last-seen OpenAI list rather than dropping back to the
    registry.
    """
    out: dict[str, list[str]] = {}
    for provider in MODELS_BY_PROVIDER:
        provider_key = api_key if provider == keyed_provider else None
        out[provider] = await get_models_for_user(
            db,
            user_id=user_id,
            provider=provider,
            api_key=provider_key,
        )
    return out
