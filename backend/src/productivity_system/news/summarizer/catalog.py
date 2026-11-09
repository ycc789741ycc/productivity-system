"""Live model-catalog fetcher with a 24h per-user DB cache.

Both Anthropic and OpenAI expose ``/models`` listing endpoints. We query
them with the user's own API key, store the result in
``model_catalog_cache``, and serve subsequent reads from cache until the
TTL expires (then refresh on the next read). On any fetch failure we
fall back to the last cached list, then to the hardcoded registry in
``models.py``, so the dropdown still has options even when the provider
is unreachable or the key is revoked.

A key the user has typed but not saved yet is looked up live without
touching the cache: the cache row belongs to the saved credential, and
an unsaved key may be abandoned.

This module deliberately does **not** spin up a background scheduler —
the refresh fires lazily when the settings page asks for a list. That
keeps the design per-user and on-demand: a user who never opens the
settings page never triggers an outbound call.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.news.summarizer.models import (
    DEFAULT_MODEL_BY_PROVIDER,
    MODELS_BY_PROVIDER,
    is_model_for_provider,
)
from productivity_system.user_settings.models import ModelCatalogCache

logger = logging.getLogger(__name__)

CACHE_TTL = timedelta(hours=24)
_FETCH_TIMEOUT_SECONDS = 8.0

CatalogSource = Literal["live", "cache", "fallback"]

# ``/models`` also returns audio, realtime, image, embedding, moderation,
# search and Responses-only (``-pro``, codex, computer-use, deep-research)
# models, none of which the summarizer can call through Chat Completions.
# Matched against the id's ``-``-separated parts, so ``gpt-4o-mini-tts``
# is dropped but ``gpt-6-luna`` is not.
_OPENAI_NON_CHAT_PARTS: frozenset[str] = frozenset(
    {
        "audio",
        "codex",
        "computer",
        "cyber",
        "dall",
        "diarize",
        "embedding",
        "image",
        "live",
        "moderation",
        "oss",
        "pro",
        "realtime",
        "research",
        "search",
        "transcribe",
        "translate",
        "tts",
        "whisper",
    }
)

# Pinned snapshots of an alias that is also listed: ``gpt-4o-2024-08-06``,
# ``gpt-4-0613``, ``claude-sonnet-4-5-20250929``.
_SNAPSHOT_SUFFIX = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8}|\d{4})$")


class ModelCatalogFetchError(Exception):
    """The provider's ``/models`` call failed. The message is user-facing."""


@dataclass(frozen=True)
class ListedModel:
    """One entry from a provider's ``/models`` response."""

    id: str
    # Release time in epoch seconds; 0 when the provider didn't say.
    created: float = 0.0


@dataclass(frozen=True)
class ModelCatalog:
    """A model list plus where it came from, for the settings dropdown."""

    models: list[str]
    source: CatalogSource
    # Set when a live lookup was attempted and failed.
    error: str | None = None


def _is_chat_model(provider: str, model_id: str) -> bool:
    # The family patterns in ``models.py`` are series-based, so a future
    # ``gpt-7`` or ``o9`` is picked up without a code change.
    if not is_model_for_provider(provider, model_id):
        return False
    return provider != "openai" or _OPENAI_NON_CHAT_PARTS.isdisjoint(model_id.split("-"))


def _is_redundant_snapshot(model_id: str, listed_ids: set[str]) -> bool:
    match = _SNAPSHOT_SUFFIX.search(model_id)
    return match is not None and model_id[: match.start()] in listed_ids


def rank_models(provider: str, entries: Iterable[ListedModel]) -> list[str]:
    """Turn a raw ``/models`` listing into dropdown order.

    Keeps chat-capable models, drops dated snapshots whose alias is also
    listed, sorts newest first by release time (ties keep the provider's
    order), and puts the provider's default model on top when listed.
    """
    unique: dict[str, ListedModel] = {}
    for entry in entries:
        if entry.id and _is_chat_model(provider, entry.id):
            unique.setdefault(entry.id, entry)
    listed_ids = set(unique)
    kept = [e for e in unique.values() if not _is_redundant_snapshot(e.id, listed_ids)]
    ranked = [e.id for e in sorted(kept, key=lambda e: -e.created)]

    default = DEFAULT_MODEL_BY_PROVIDER.get(provider)
    if default in ranked:
        ranked.remove(default)
        ranked.insert(0, default)
    return ranked


def _get_epoch_seconds(value: object) -> float:
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, int | float):
        return float(value)
    return 0.0


async def _fetch_claude_models(api_key: str) -> list[ListedModel]:
    from anthropic import (
        APIConnectionError,
        APIStatusError,
        AsyncAnthropic,
        AuthenticationError,
    )

    client = AsyncAnthropic(api_key=api_key, timeout=_FETCH_TIMEOUT_SECONDS)
    entries: list[ListedModel] = []
    try:
        # ``models.list`` paginates; iterate to collect every page.
        async for model in client.models.list():
            model_id = getattr(model, "id", None)
            if isinstance(model_id, str) and model_id:
                created = _get_epoch_seconds(getattr(model, "created_at", None))
                entries.append(ListedModel(id=model_id, created=created))
    except AuthenticationError as exc:
        logger.info("claude model-list fetch rejected: status=%s", exc.status_code)
        raise ModelCatalogFetchError("Anthropic rejected the API key (401).") from exc
    except APIStatusError as exc:
        logger.info("claude model-list fetch failed: status=%s", exc.status_code)
        raise ModelCatalogFetchError(f"Anthropic API error: {exc.status_code}") from exc
    except APIConnectionError as exc:
        logger.info("claude model-list fetch failed: %s", exc)
        raise ModelCatalogFetchError("Could not reach Anthropic.") from exc
    return entries


async def _fetch_openai_models(api_key: str) -> list[ListedModel]:
    from openai import (
        APIConnectionError,
        APIStatusError,
        AsyncOpenAI,
        AuthenticationError,
    )

    client = AsyncOpenAI(api_key=api_key, timeout=_FETCH_TIMEOUT_SECONDS)
    entries: list[ListedModel] = []
    try:
        page = await client.models.list()
        for model in page.data:
            model_id = getattr(model, "id", None)
            if isinstance(model_id, str) and model_id:
                created = _get_epoch_seconds(getattr(model, "created", None))
                entries.append(ListedModel(id=model_id, created=created))
    except AuthenticationError as exc:
        logger.info("openai model-list fetch rejected: status=%s", exc.status_code)
        raise ModelCatalogFetchError("OpenAI rejected the API key (401).") from exc
    except APIStatusError as exc:
        logger.info("openai model-list fetch failed: status=%s", exc.status_code)
        raise ModelCatalogFetchError(f"OpenAI API error: {exc.status_code}") from exc
    except APIConnectionError as exc:
        logger.info("openai model-list fetch failed: %s", exc)
        raise ModelCatalogFetchError("Could not reach OpenAI.") from exc
    return entries


async def get_live_models(provider: str, api_key: str) -> list[str]:
    """Fetch and rank ``provider``'s live list.

    Raises ``ModelCatalogFetchError`` when the call fails or yields no
    model the summarizer can use.
    """
    if provider == "claude":
        entries = await _fetch_claude_models(api_key)
    elif provider == "openai":
        entries = await _fetch_openai_models(api_key)
    else:
        raise ModelCatalogFetchError(f"Unsupported provider: {provider}")
    ranked = rank_models(provider, entries)
    if not ranked:
        raise ModelCatalogFetchError("The provider returned no chat models for this key.")
    return ranked


def get_fallback_models(provider: str) -> list[str]:
    return list(MODELS_BY_PROVIDER.get(provider, ()))


def _is_fresh(fetched_at: datetime) -> bool:
    # Stored timestamps are timezone-aware (server_default=now()); compare
    # in UTC to avoid naive/aware mismatches.
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - fetched_at < CACHE_TTL


async def get_models_with_unsaved_key(provider: str, api_key: str) -> ModelCatalog:
    """Look up ``provider``'s list with a key that isn't saved yet.

    Never reads or writes the cache. On failure, serves the registry with
    the reason, so the user sees why before they try to save the key.
    """
    try:
        return ModelCatalog(models=await get_live_models(provider, api_key), source="live")
    except ModelCatalogFetchError as exc:
        return ModelCatalog(models=get_fallback_models(provider), source="fallback", error=str(exc))


async def get_models_for_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    provider: str,
    api_key: str | None,
    is_refresh: bool = False,
) -> ModelCatalog:
    """Return a model list for ``(user, provider)``.

    Cache hit (fresh, and not ``is_refresh``): return the stored list.
    Otherwise fetch live with ``api_key`` and upsert the cache row.
    Live fetch failure or no key: serve the last cached value if any,
    otherwise the hardcoded registry. The dropdown is never empty for a
    supported provider — that would lock the user out of changing the
    setting after a transient outage.
    """
    if provider not in MODELS_BY_PROVIDER:
        return ModelCatalog(models=[], source="fallback")

    cached: ModelCatalogCache | None = await db.get(ModelCatalogCache, (user_id, provider))
    if cached is not None and not is_refresh and _is_fresh(cached.fetched_at):
        return ModelCatalog(models=list(cached.model_ids), source="cache")

    error: str | None = None
    if api_key:
        try:
            live = await get_live_models(provider, api_key)
        except ModelCatalogFetchError as exc:
            error = str(exc)
        else:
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
            return ModelCatalog(models=list(live), source="live")

    if cached is not None:
        return ModelCatalog(models=list(cached.model_ids), source="cache", error=error)
    return ModelCatalog(models=get_fallback_models(provider), source="fallback", error=error)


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
        catalog = await get_models_for_user(
            db,
            user_id=user_id,
            provider=provider,
            api_key=provider_key,
        )
        out[provider] = catalog.models
    return out
