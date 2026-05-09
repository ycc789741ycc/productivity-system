"""Unit tests for the live model-catalog fetchers + cache helpers.

We mock the provider HTTP endpoints with respx so no real network is
hit. The cache layer itself (get_models_for_user) is exercised in the
integration suite, which has a real Postgres to back ModelCatalogCache.
"""

from __future__ import annotations

import respx
from httpx import Response

from productivity_system.news.summarizer.catalog import (
    _fetch_claude_models,
    _fetch_openai_models,
)


@respx.mock
async def test_claude_fetch_returns_ids() -> None:
    respx.get("https://api.anthropic.com/v1/models").mock(
        return_value=Response(
            200,
            json={
                "data": [
                    {"id": "claude-haiku-4-5", "type": "model"},
                    {"id": "claude-sonnet-4-6", "type": "model"},
                ],
                "has_more": False,
            },
        )
    )
    ids = await _fetch_claude_models("sk-ant-good")
    assert ids == ["claude-haiku-4-5", "claude-sonnet-4-6"]


@respx.mock
async def test_claude_fetch_returns_none_on_auth_failure() -> None:
    respx.get("https://api.anthropic.com/v1/models").mock(
        return_value=Response(401, json={"error": {"type": "authentication_error"}})
    )
    assert await _fetch_claude_models("sk-ant-bad") is None


@respx.mock
async def test_claude_fetch_returns_none_on_5xx() -> None:
    respx.get("https://api.anthropic.com/v1/models").mock(return_value=Response(503))
    assert await _fetch_claude_models("sk-ant-x") is None


@respx.mock
async def test_openai_fetch_filters_to_chat_models() -> None:
    respx.get("https://api.openai.com/v1/models").mock(
        return_value=Response(
            200,
            json={
                "data": [
                    {"id": "gpt-4o-mini", "object": "model"},
                    {"id": "gpt-4o", "object": "model"},
                    {"id": "text-embedding-3-small", "object": "model"},
                    {"id": "whisper-1", "object": "model"},
                    {"id": "dall-e-3", "object": "model"},
                    {"id": "tts-1", "object": "model"},
                    {"id": "o1-mini", "object": "model"},
                ],
            },
        )
    )
    ids = await _fetch_openai_models("sk-good")
    assert ids is not None
    # Only chat-completion-compatible prefixes survive.
    assert set(ids) == {"gpt-4o-mini", "gpt-4o", "o1-mini"}
    # And no embeddings/audio/image models leak through.
    assert "whisper-1" not in ids
    assert "text-embedding-3-small" not in ids


@respx.mock
async def test_openai_fetch_returns_none_on_auth_failure() -> None:
    respx.get("https://api.openai.com/v1/models").mock(return_value=Response(401))
    assert await _fetch_openai_models("sk-bad") is None
