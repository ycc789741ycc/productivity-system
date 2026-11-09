"""Unit tests for the live model-catalog fetchers and ranking.

We mock the provider HTTP endpoints with respx so no real network is
hit. The cache layer itself (get_models_for_user) is exercised in the
integration suite, which has a real Postgres to back ModelCatalogCache.
"""

from __future__ import annotations

import re

import pytest
import respx
from httpx import Response

from productivity_system.news.summarizer.catalog import (
    ListedModel,
    ModelCatalogFetchError,
    get_live_models,
    get_models_with_unsaved_key,
    rank_models,
)
from productivity_system.news.summarizer.models import (
    CLAUDE_MODELS,
    DEFAULT_MODEL_BY_PROVIDER,
    MODELS_BY_PROVIDER,
    OPENAI_MODELS,
)

ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"


def _openai(model_id: str, created: int = 0) -> ListedModel:
    return ListedModel(id=model_id, created=float(created))


# --- ranking -------------------------------------------------------------


@pytest.mark.parametrize(
    "model_id",
    [
        "text-embedding-3-small",
        "whisper-1",
        "dall-e-3",
        "tts-1",
        "omni-moderation-latest",
        "gpt-4o-mini-tts",
        "gpt-4o-transcribe",
        "gpt-4o-mini-transcribe",
        "gpt-realtime-2.1",
        "gpt-realtime-whisper",
        "gpt-live-1",
        "gpt-audio-1.5",
        "gpt-image-2",
        "chatgpt-image-latest",
        "gpt-4o-search-preview",
        "o3-deep-research",
        "computer-use-preview",
        "gpt-5.3-codex",
        "gpt-5.5-pro",
        "gpt-6-cyber",
        "gpt-oss-20b",
        "chat-latest",
        "babbage-002",
    ],
)
def test_openai_ranking_drops_non_chat_models(model_id: str) -> None:
    assert rank_models("openai", [_openai(model_id), _openai("gpt-6-astra")]) == ["gpt-6-astra"]


def test_openai_ranking_orders_newest_first_by_created() -> None:
    entries = [
        _openai("o3", created=100),
        _openai("gpt-4o", created=50),
        _openai("gpt-6-astra", created=300),
        _openai("gpt-5.6-sol", created=200),
    ]
    # Not lexicographic: ``o3`` would sort above every ``gpt-*`` by string.
    assert rank_models("openai", entries) == ["gpt-6-astra", "gpt-5.6-sol", "o3", "gpt-4o"]


def test_openai_ranking_keeps_future_series() -> None:
    entries = [_openai("gpt-7-nova", created=2), _openai("o9-mini", created=1)]
    assert rank_models("openai", entries) == ["gpt-7-nova", "o9-mini"]


def test_ranking_drops_dated_snapshot_when_alias_listed() -> None:
    entries = [
        _openai("gpt-4o", created=10),
        _openai("gpt-4o-2024-08-06", created=20),
        _openai("gpt-4-0613", created=5),
        _openai("gpt-4", created=4),
    ]
    assert rank_models("openai", entries) == ["gpt-4o", "gpt-4"]


def test_ranking_keeps_snapshot_without_alias() -> None:
    entries = [ListedModel(id="claude-sonnet-4-5-20250929", created=1)]
    assert rank_models("claude", entries) == ["claude-sonnet-4-5-20250929"]


def test_ranking_puts_default_model_on_top() -> None:
    default = DEFAULT_MODEL_BY_PROVIDER["openai"]
    entries = [_openai("gpt-6-astra", created=300), _openai(default, created=100)]
    assert rank_models("openai", entries) == [default, "gpt-6-astra"]


def test_ranking_keeps_provider_order_without_timestamps() -> None:
    entries = [ListedModel(id="claude-b"), ListedModel(id="claude-a")]
    assert rank_models("claude", entries) == ["claude-b", "claude-a"]


def test_ranking_drops_duplicates_and_foreign_ids() -> None:
    entries = [ListedModel(id="claude-x"), ListedModel(id="claude-x"), ListedModel(id="gpt-6")]
    assert rank_models("claude", entries) == ["claude-x"]


# --- fallback registry ---------------------------------------------------


@pytest.mark.parametrize("provider", sorted(MODELS_BY_PROVIDER))
def test_registry_is_non_empty_and_starts_with_default(provider: str) -> None:
    models = MODELS_BY_PROVIDER[provider]
    assert models
    assert models[0] == DEFAULT_MODEL_BY_PROVIDER[provider]


def test_registry_survives_its_own_filter() -> None:
    # A fallback the live filter would reject would vanish once a key is set.
    assert rank_models("claude", [ListedModel(id=m) for m in CLAUDE_MODELS]) == list(CLAUDE_MODELS)
    assert rank_models("openai", [_openai(m) for m in OPENAI_MODELS]) == list(OPENAI_MODELS)


# --- live fetch ----------------------------------------------------------


@respx.mock
async def test_claude_live_models_sorted_by_created_at() -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "data": [
                    {
                        "id": "claude-older",
                        "type": "model",
                        "display_name": "Older",
                        "created_at": "2025-01-01T00:00:00Z",
                    },
                    {
                        "id": "claude-newer",
                        "type": "model",
                        "display_name": "Newer",
                        "created_at": "2026-06-01T00:00:00Z",
                    },
                ],
                "has_more": False,
            },
        )
    )
    assert await get_live_models("claude", "sk-ant-good") == ["claude-newer", "claude-older"]


@respx.mock
async def test_openai_live_models_filtered_and_sorted() -> None:
    respx.get(OPENAI_MODELS_URL).mock(
        return_value=Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "o3", "object": "model", "created": 100, "owned_by": "openai"},
                    {"id": "gpt-6-astra", "object": "model", "created": 300, "owned_by": "openai"},
                    {"id": "whisper-1", "object": "model", "created": 400, "owned_by": "openai"},
                    {"id": "gpt-4o", "object": "model", "created": 50, "owned_by": "openai"},
                ],
            },
        )
    )
    assert await get_live_models("openai", "sk-good") == ["gpt-6-astra", "o3", "gpt-4o"]


@respx.mock
@pytest.mark.parametrize(
    ("provider", "url", "status", "message"),
    [
        ("claude", ANTHROPIC_MODELS_URL, 401, "Anthropic rejected the API key (401)."),
        ("claude", ANTHROPIC_MODELS_URL, 503, "Anthropic API error: 503"),
        ("openai", OPENAI_MODELS_URL, 401, "OpenAI rejected the API key (401)."),
        ("openai", OPENAI_MODELS_URL, 500, "OpenAI API error: 500"),
    ],
)
async def test_live_fetch_failure_raises_typed_error(
    provider: str, url: str, status: int, message: str
) -> None:
    respx.get(url).mock(return_value=Response(status, json={"error": {"message": "x"}}))
    with pytest.raises(ModelCatalogFetchError, match=re.escape(message)):
        await get_live_models(provider, "sk-x")


@respx.mock
async def test_live_fetch_with_no_chat_models_raises() -> None:
    respx.get(OPENAI_MODELS_URL).mock(
        return_value=Response(200, json={"object": "list", "data": [{"id": "whisper-1"}]})
    )
    with pytest.raises(ModelCatalogFetchError):
        await get_live_models("openai", "sk-good")


@respx.mock
async def test_unsaved_key_failure_falls_back_with_reason() -> None:
    respx.get(OPENAI_MODELS_URL).mock(return_value=Response(401))
    catalog = await get_models_with_unsaved_key("openai", "sk-typo")
    assert catalog.source == "fallback"
    assert catalog.models == list(OPENAI_MODELS)
    assert catalog.error == "OpenAI rejected the API key (401)."


@respx.mock
async def test_unsaved_key_success_is_live() -> None:
    respx.get(OPENAI_MODELS_URL).mock(
        return_value=Response(200, json={"object": "list", "data": [{"id": "gpt-6-astra"}]})
    )
    catalog = await get_models_with_unsaved_key("openai", "sk-good")
    assert catalog.source == "live"
    assert catalog.models == ["gpt-6-astra"]
    assert catalog.error is None
