"""End-to-end tests for the per-user model catalog cache.

These verify that GET /api/v1/user/settings:
  * fetches live from the provider when no cache row exists,
  * persists the result to ``model_catalog_cache``,
  * serves cached values on subsequent calls without re-hitting the API,
  * refreshes after the TTL expires,
  * and falls back to the hardcoded registry when the live fetch fails.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import respx
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from productivity_system.news.summarizer.models import CLAUDE_MODELS, OPENAI_MODELS

ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"


@respx.mock
async def test_get_with_no_key_falls_back_to_registry(authed_client: AsyncClient) -> None:
    """A user with no API key triggers no outbound calls — the dropdown is
    populated from the hardcoded registry."""
    # No respx routes registered: any HTTP attempt would 404 and surface
    # as a test failure. This proves we don't probe without a key.
    body = (await authed_client.get("/api/v1/user/settings")).json()
    assert body["available_models"]["claude"] == list(CLAUDE_MODELS)
    assert body["available_models"]["openai"] == list(OPENAI_MODELS)


@respx.mock
async def test_live_models_replace_registry_for_keyed_provider(
    authed_client: AsyncClient,
) -> None:
    """After the user saves a Claude key, GET /settings returns the live
    Claude list — not the hardcoded one — and caches it."""
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [
                    {"id": "claude-haiku-4-5", "type": "model"},
                    {"id": "claude-some-future-model", "type": "model"},
                ],
                "has_more": False,
            },
        )
    )
    patch = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    assert patch.status_code == 200, patch.text

    body = (await authed_client.get("/api/v1/user/settings")).json()
    assert body["available_models"]["claude"] == [
        "claude-haiku-4-5",
        "claude-some-future-model",
    ]
    # The non-keyed provider still renders from the registry so the user
    # can switch over without first entering an OpenAI key.
    assert body["available_models"]["openai"] == list(OPENAI_MODELS)


@respx.mock
async def test_cache_serves_subsequent_reads_without_refetch(
    authed_client: AsyncClient,
) -> None:
    route = respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={"data": [{"id": "claude-haiku-4-5", "type": "model"}], "has_more": False},
        )
    )
    await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    calls_after_patch = route.call_count
    # PATCH triggers (1) credential validation + (2) the post-update view
    # build, both of which hit the models endpoint. The follow-up GET
    # should hit cache and add zero further calls.
    await authed_client.get("/api/v1/user/settings")
    assert route.call_count == calls_after_patch


@respx.mock
async def test_cache_refreshes_after_ttl(
    authed_client: AsyncClient,
    _engine: AsyncEngine,
) -> None:
    """Backdating the cache row past the TTL forces a live re-fetch on the
    next read."""
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [{"id": "claude-haiku-4-5", "type": "model"}],
                "has_more": False,
            },
        )
    )
    await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )

    factory = async_sessionmaker(_engine, expire_on_commit=False)
    async with factory() as db:
        await db.execute(
            text("UPDATE model_catalog_cache SET fetched_at = :ts WHERE provider = 'claude'"),
            {"ts": datetime.now(UTC) - timedelta(hours=25)},
        )
        await db.commit()

    # Swap the live response so we can detect the refresh.
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [
                    {"id": "claude-haiku-4-5", "type": "model"},
                    {"id": "claude-newly-released", "type": "model"},
                ],
                "has_more": False,
            },
        )
    )
    body = (await authed_client.get("/api/v1/user/settings")).json()
    assert "claude-newly-released" in body["available_models"]["claude"]


@respx.mock
async def test_saving_new_key_invalidates_cache(
    authed_client: AsyncClient,
    _engine: AsyncEngine,
) -> None:
    """A second PATCH that replaces the API key must drop the old cache so
    the response (and subsequent reads) reflect what the new key can see."""
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [{"id": "claude-from-old-key", "type": "model"}],
                "has_more": False,
            },
        )
    )
    first = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-old"},
    )
    assert first.status_code == 200
    assert "claude-from-old-key" in first.json()["available_models"]["claude"]

    # Swap the live response and replace the key. The new PATCH must
    # invalidate the cache so the response shows the *new* key's list.
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [{"id": "claude-from-new-key", "type": "model"}],
                "has_more": False,
            },
        )
    )
    second = await authed_client.patch(
        "/api/v1/user/settings",
        json={"api_key": "sk-ant-new"},
    )
    assert second.status_code == 200
    assert "claude-from-new-key" in second.json()["available_models"]["claude"]
    assert "claude-from-old-key" not in second.json()["available_models"]["claude"]


@respx.mock
async def test_falls_back_to_registry_when_live_fetch_fails(
    authed_client: AsyncClient,
    _engine: AsyncEngine,
) -> None:
    """Live fetch returning 5xx should not leave the dropdown empty — fall
    through to the hardcoded list when there's no cached value."""
    # Seed a valid key first so PATCH validation passes …
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={"data": [{"id": "claude-haiku-4-5", "type": "model"}], "has_more": False},
        )
    )
    await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    # … then drop the cache row and have the provider start failing.
    factory = async_sessionmaker(_engine, expire_on_commit=False)
    async with factory() as db:
        await db.execute(text("DELETE FROM model_catalog_cache"))
        await db.commit()
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(503))

    body = (await authed_client.get("/api/v1/user/settings")).json()
    # Hardcoded registry fallback — never empty for a supported provider.
    assert body["available_models"]["claude"] == list(CLAUDE_MODELS)
