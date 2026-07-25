"""Unit tests for the credential validator.

We mock the provider's ``GET /v1/models`` endpoint via respx so no real
network is hit. The Anthropic and OpenAI SDKs both layer on httpx, so
respx intercepts cleanly.
"""

from __future__ import annotations

import respx
from httpx import Response
from pydantic import SecretStr

from productivity_system.news.summarizer.validate import validate_credentials
from productivity_system.user_settings.service import ResolvedAIConfig


async def test_no_op_when_provider_is_none() -> None:
    config = ResolvedAIConfig(provider="none", api_key=None, model=None)
    result = await validate_credentials(config)
    assert result.ok is True


async def test_no_op_when_key_missing() -> None:
    config = ResolvedAIConfig(provider="claude", api_key=None, model="claude-haiku-4-5")
    result = await validate_credentials(config)
    assert result.ok is True


@respx.mock
async def test_claude_valid_key() -> None:
    respx.get("https://api.anthropic.com/v1/models").mock(
        return_value=Response(200, json={"data": [{"id": "claude-haiku-4-5"}]})
    )
    config = ResolvedAIConfig(
        provider="claude", api_key=SecretStr("sk-ant-good"), model="claude-haiku-4-5"
    )
    result = await validate_credentials(config)
    assert result.ok is True
    assert result.error is None


@respx.mock
async def test_claude_invalid_key_returns_error() -> None:
    respx.get("https://api.anthropic.com/v1/models").mock(
        return_value=Response(401, json={"error": {"type": "authentication_error"}})
    )
    config = ResolvedAIConfig(
        provider="claude", api_key=SecretStr("sk-ant-bad"), model="claude-haiku-4-5"
    )
    result = await validate_credentials(config)
    assert result.ok is False
    assert result.error is not None
    assert "401" in result.error or "rejected" in result.error.lower()


@respx.mock
async def test_openai_valid_key() -> None:
    respx.get("https://api.openai.com/v1/models").mock(
        return_value=Response(200, json={"data": [{"id": "gpt-4o-mini"}]})
    )
    config = ResolvedAIConfig(provider="openai", api_key=SecretStr("sk-good"), model="gpt-4o-mini")
    result = await validate_credentials(config)
    assert result.ok is True


@respx.mock
async def test_openai_invalid_key_returns_error() -> None:
    respx.get("https://api.openai.com/v1/models").mock(
        return_value=Response(401, json={"error": {"message": "Incorrect API key"}})
    )
    config = ResolvedAIConfig(provider="openai", api_key=SecretStr("sk-bad"), model="gpt-4o-mini")
    result = await validate_credentials(config)
    assert result.ok is False
    assert result.error is not None
    assert "401" in result.error or "rejected" in result.error.lower()


async def test_vllm_requires_base_url() -> None:
    config = ResolvedAIConfig(
        provider="vllm", api_key=SecretStr("EMPTY"), model="my-model", base_url=None
    )
    result = await validate_credentials(config)
    assert result.ok is False
    assert result.error is not None
    assert "base url" in result.error.lower()


@respx.mock
async def test_vllm_valid_server() -> None:
    respx.get("http://localhost:8001/v1/models").mock(
        return_value=Response(200, json={"data": [{"id": "my-model"}]})
    )
    config = ResolvedAIConfig(
        provider="vllm",
        api_key=SecretStr("EMPTY"),
        model="my-model",
        base_url="http://localhost:8001/v1",
    )
    result = await validate_credentials(config)
    assert result.ok is True


@respx.mock
async def test_vllm_unreachable_server_returns_error() -> None:
    respx.get("http://localhost:8001/v1/models").mock(
        return_value=Response(401, json={"error": "unauthorized"})
    )
    config = ResolvedAIConfig(
        provider="vllm",
        api_key=SecretStr("wrong-token"),
        model="my-model",
        base_url="http://localhost:8001/v1",
    )
    result = await validate_credentials(config)
    assert result.ok is False
    assert result.error is not None
