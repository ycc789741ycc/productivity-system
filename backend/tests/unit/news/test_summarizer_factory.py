from __future__ import annotations

from pydantic import SecretStr

from productivity_system.config import Settings
from productivity_system.news.summarizer import NullSummarizer, build_summarizer


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+asyncpg://x:x@localhost/x",
        "admin_username": "admin",
        "admin_password": SecretStr("supersecret"),
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_factory_returns_null_when_provider_is_none() -> None:
    settings = _make_settings(news_ai_provider="none")
    assert isinstance(build_summarizer(settings), NullSummarizer)


def test_factory_falls_back_to_null_when_claude_key_missing() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=None)
    assert isinstance(build_summarizer(settings), NullSummarizer)


def test_factory_falls_back_to_null_when_openai_key_missing() -> None:
    settings = _make_settings(news_ai_provider="openai", openai_api_key=None)
    assert isinstance(build_summarizer(settings), NullSummarizer)


def test_factory_returns_claude_when_configured() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("sk-test"))
    summarizer = build_summarizer(settings)
    assert summarizer.__class__.__name__ == "ClaudeSummarizer"


def test_factory_returns_openai_when_configured() -> None:
    settings = _make_settings(news_ai_provider="openai", openai_api_key=SecretStr("sk-test"))
    summarizer = build_summarizer(settings)
    assert summarizer.__class__.__name__ == "OpenAISummarizer"
