"""End-to-end tests for POST /api/v1/user/settings/models.

The endpoint lists a provider's current models for the settings
dropdown: live with a typed-but-unsaved key (cache untouched), or via
the per-user cache with the saved / env key. It never returns an empty
list for a supported provider.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import respx
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from productivity_system.news.summarizer.models import (
    CLAUDE_MODELS,
    DEFAULT_MODEL_BY_PROVIDER,
    OPENAI_MODELS,
)

ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
ENDPOINT = "/api/v1/user/settings/models"


def _anthropic_list(*ids: str) -> Response:
    return Response(
        200, json={"data": [{"id": i, "type": "model"} for i in ids], "has_more": False}
    )


def _openai_list(*entries: tuple[str, int]) -> Response:
    return Response(
        200,
        json={
            "object": "list",
            "data": [
                {"id": i, "object": "model", "created": c, "owned_by": "openai"} for i, c in entries
            ],
        },
    )


async def _count_cache_rows(engine: AsyncEngine) -> int:
    async with async_sessionmaker(engine)() as db:
        result = await db.execute(text("SELECT count(*) FROM model_catalog_cache"))
        return int(result.scalar_one())


@pytest.fixture
def _env_openai_key(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from productivity_system.config import get_settings

    monkeypatch.setenv("OPENAI_API_KEY", "sk-env-openai")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("OPENAI_API_KEY")
    get_settings.cache_clear()


async def test_unauthenticated_returns_401(client: AsyncClient) -> None:
    resp = await client.post(ENDPOINT, json={"provider": "openai"})
    assert resp.status_code == 401


async def test_rejects_provider_without_catalog(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(ENDPOINT, json={"provider": "vllm"})
    assert resp.status_code == 422


@respx.mock
async def test_unsaved_key_lists_live_models_without_caching(
    authed_client: AsyncClient, _engine: AsyncEngine
) -> None:
    route = respx.get(OPENAI_MODELS_URL).mock(
        return_value=_openai_list(
            ("o3", 100), ("gpt-6-astra", 300), ("whisper-1", 400), ("gpt-4o", 50)
        )
    )
    resp = await authed_client.post(ENDPOINT, json={"provider": "openai", "api_key": "sk-typed"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == {
        "provider": "openai",
        "models": ["gpt-6-astra", "o3", "gpt-4o"],
        "default_model": DEFAULT_MODEL_BY_PROVIDER["openai"],
        "source": "live",
        "error": None,
    }
    assert route.calls.last.request.headers["authorization"] == "Bearer sk-typed"
    # The typed key isn't saved yet, so nothing is cached under it.
    assert await _count_cache_rows(_engine) == 0


@respx.mock
async def test_unsaved_key_failure_returns_registry_with_reason(
    authed_client: AsyncClient,
) -> None:
    respx.get(OPENAI_MODELS_URL).mock(return_value=Response(401))
    resp = await authed_client.post(ENDPOINT, json={"provider": "openai", "api_key": "sk-typo"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["models"] == list(OPENAI_MODELS)
    assert body["source"] == "fallback"
    assert body["error"] == "OpenAI rejected the API key (401)."


@respx.mock
async def test_no_key_returns_registry_without_calling_out(authed_client: AsyncClient) -> None:
    # No respx routes: any outbound call would fail the test.
    body = (await authed_client.post(ENDPOINT, json={"provider": "claude"})).json()
    assert body["models"] == list(CLAUDE_MODELS)
    assert body["source"] == "fallback"
    assert body["error"] is None


@respx.mock
async def test_saved_key_is_served_from_cache(authed_client: AsyncClient) -> None:
    route = respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=_anthropic_list("claude-live-a", "claude-live-b")
    )
    patch = await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-good"}
    )
    assert patch.status_code == 200, patch.text
    calls_after_patch = route.call_count

    body = (await authed_client.post(ENDPOINT, json={"provider": "claude"})).json()
    assert body["models"] == ["claude-live-a", "claude-live-b"]
    assert body["source"] == "cache"
    assert route.call_count == calls_after_patch


@respx.mock
async def test_refresh_bypasses_fresh_cache(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-live-a"))
    await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-good"}
    )
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=_anthropic_list("claude-just-released", "claude-live-a")
    )

    body = (
        await authed_client.post(ENDPOINT, json={"provider": "claude", "is_refresh": True})
    ).json()
    assert body["source"] == "live"
    assert body["models"] == ["claude-just-released", "claude-live-a"]
    # The refreshed list is what the cache now serves.
    cached = (await authed_client.post(ENDPOINT, json={"provider": "claude"})).json()
    assert cached["source"] == "cache"
    assert cached["models"] == ["claude-just-released", "claude-live-a"]


@respx.mock
async def test_changing_saved_key_refreshes_the_list(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-from-old-key"))
    await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-old"}
    )
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-from-new-key"))
    await authed_client.patch("/api/v1/user/settings", json={"api_key": "sk-ant-new"})

    body = (await authed_client.post(ENDPOINT, json={"provider": "claude"})).json()
    assert body["models"] == ["claude-from-new-key"]


@respx.mock
async def test_saved_key_fetch_failure_falls_back_to_registry(
    authed_client: AsyncClient, _engine: AsyncEngine
) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-live-a"))
    await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-good"}
    )
    async with async_sessionmaker(_engine)() as db:
        await db.execute(text("DELETE FROM model_catalog_cache"))
        await db.commit()
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(503))

    body = (await authed_client.post(ENDPOINT, json={"provider": "claude"})).json()
    assert body["models"] == list(CLAUDE_MODELS)
    assert body["source"] == "fallback"
    assert body["error"] == "Anthropic API error: 503"


@respx.mock
async def test_refresh_failure_keeps_cached_list(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-live-a"))
    await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-good"}
    )
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(503))

    body = (
        await authed_client.post(ENDPOINT, json={"provider": "claude", "is_refresh": True})
    ).json()
    assert body["models"] == ["claude-live-a"]
    assert body["source"] == "cache"
    assert body["error"] == "Anthropic API error: 503"


@respx.mock
async def test_saved_key_for_other_provider_uses_env_key(
    _env_openai_key: None, authed_client: AsyncClient
) -> None:
    """A user keyed for Claude who looks at OpenAI gets the list the
    server's OpenAI key sees — never their Anthropic key sent to OpenAI."""
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=_anthropic_list("claude-live-a"))
    await authed_client.patch(
        "/api/v1/user/settings", json={"news_ai_provider": "claude", "api_key": "sk-ant-good"}
    )
    route = respx.get(OPENAI_MODELS_URL).mock(return_value=_openai_list(("gpt-6-astra", 1)))

    body = (await authed_client.post(ENDPOINT, json={"provider": "openai"})).json()
    assert body["models"] == ["gpt-6-astra"]
    assert body["source"] == "live"
    assert route.calls.last.request.headers["authorization"] == "Bearer sk-env-openai"
