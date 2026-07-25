from __future__ import annotations

from pydantic import SecretStr

from productivity_system.news.summarizer import NullSummarizer, build_summarizer
from productivity_system.user_settings.service import ResolvedAIConfig


def test_factory_returns_null_when_provider_is_none() -> None:
    config = ResolvedAIConfig(provider="none", api_key=None, model=None)
    assert isinstance(build_summarizer(config), NullSummarizer)


def test_factory_falls_back_to_null_when_key_missing() -> None:
    config = ResolvedAIConfig(provider="claude", api_key=None, model="claude-haiku-4-5")
    assert isinstance(build_summarizer(config), NullSummarizer)


def test_factory_returns_claude_when_configured() -> None:
    config = ResolvedAIConfig(
        provider="claude", api_key=SecretStr("sk-test"), model="claude-haiku-4-5"
    )
    summarizer = build_summarizer(config)
    assert summarizer.__class__.__name__ == "ClaudeSummarizer"


def test_factory_returns_openai_when_configured() -> None:
    config = ResolvedAIConfig(provider="openai", api_key=SecretStr("sk-test"), model="gpt-4o-mini")
    summarizer = build_summarizer(config)
    assert summarizer.__class__.__name__ == "OpenAISummarizer"


def test_factory_falls_back_to_null_when_vllm_base_url_missing() -> None:
    config = ResolvedAIConfig(
        provider="vllm", api_key=SecretStr("EMPTY"), model=None, base_url=None
    )
    assert isinstance(build_summarizer(config), NullSummarizer)


def test_factory_returns_vllm_when_configured() -> None:
    config = ResolvedAIConfig(
        provider="vllm",
        api_key=SecretStr("EMPTY"),
        model="my-model",
        base_url="http://localhost:8001/v1",
    )
    summarizer = build_summarizer(config)
    assert summarizer.__class__.__name__ == "VLLMSummarizer"
