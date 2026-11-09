from __future__ import annotations

import uuid

from cryptography.fernet import Fernet
from pydantic import SecretStr

from productivity_system.config import Settings
from productivity_system.news.summarizer.models import DEFAULT_MODEL_BY_PROVIDER
from productivity_system.user_settings.crypto import encrypt_secret
from productivity_system.user_settings.models import UserSettings
from productivity_system.user_settings.service import resolve_ai_config


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+asyncpg://x:x@localhost/x",
        "admin_username": "admin",
        "admin_password": SecretStr("supersecret"),
        "settings_encryption_key": SecretStr(Fernet.generate_key().decode()),
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_no_user_settings_uses_env_provider_and_key() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    config = resolve_ai_config(settings, None)
    assert config.provider == "claude"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "env-key"


def test_user_provider_overrides_env_provider() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_provider="openai",
        api_key_encrypted=encrypt_secret(settings, "user-openai-key"),
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "openai"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "user-openai-key"


def test_explicit_user_none_disables_summarization_even_when_env_is_set() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(user_id=uuid.uuid4(), news_ai_provider="none")
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "none"
    assert config.api_key is None


def test_user_key_overrides_env_key_for_same_provider() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        api_key_encrypted=encrypt_secret(settings, "user-key"),
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "claude"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "user-key"


def test_falls_back_to_env_key_when_user_has_no_key() -> None:
    settings = _make_settings(news_ai_provider="openai", openai_api_key=SecretStr("env-openai"))
    user_row = UserSettings(user_id=uuid.uuid4(), news_ai_provider="openai")
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "openai"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "env-openai"


def test_returns_no_key_when_neither_user_nor_env_has_one() -> None:
    settings = _make_settings(news_ai_provider="claude")
    user_row = UserSettings(user_id=uuid.uuid4(), news_ai_provider="claude")
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "claude"
    assert config.api_key is None


def test_explicit_disable_short_circuits_to_none() -> None:
    """The master switch overrides everything else."""
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_enabled=False,
        news_ai_provider="claude",
        api_key_encrypted=encrypt_secret(settings, "user-key"),
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "none"
    assert config.api_key is None
    assert config.model is None


def test_provider_default_model_when_user_model_missing() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(user_id=uuid.uuid4(), news_ai_provider="claude")
    config = resolve_ai_config(settings, user_row)
    assert config.model == DEFAULT_MODEL_BY_PROVIDER["claude"]


def test_user_model_used_when_valid_for_provider() -> None:
    settings = _make_settings(news_ai_provider="claude", anthropic_api_key=SecretStr("env-key"))
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_provider="claude",
        news_ai_model="claude-opus-4-7",
    )
    config = resolve_ai_config(settings, user_row)
    assert config.model == "claude-opus-4-7"


def test_vllm_requires_base_url() -> None:
    """No base URL means the provider isn't usable — falls through like a
    missing key does for the hosted providers, rather than erroring."""
    settings = _make_settings(news_ai_provider="claude")
    user_row = UserSettings(user_id=uuid.uuid4(), news_ai_provider="vllm")
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "vllm"
    assert config.api_key is None
    assert config.base_url is None


def test_vllm_with_base_url_and_no_key_uses_placeholder() -> None:
    """Most vLLM deployments don't enforce auth; the OpenAI-compatible
    client still needs a non-empty api_key string."""
    settings = _make_settings(news_ai_provider="claude")
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_provider="vllm",
        news_ai_base_url="http://localhost:8001/v1",
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "vllm"
    assert config.base_url == "http://localhost:8001/v1"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "EMPTY"


def test_vllm_uses_stored_key_when_present() -> None:
    settings = _make_settings(news_ai_provider="claude")
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_provider="vllm",
        news_ai_base_url="http://localhost:8001/v1",
        news_ai_model="my-model",
        api_key_encrypted=encrypt_secret(settings, "vllm-token"),
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "vllm"
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "vllm-token"
    assert config.model == "my-model"


def test_user_model_ignored_when_not_valid_for_resolved_provider() -> None:
    """User had a Claude model stored, then switched to OpenAI; the stale
    model is ignored and OpenAI's default is used instead."""
    settings = _make_settings(news_ai_provider="openai", openai_api_key=SecretStr("env-openai"))
    user_row = UserSettings(
        user_id=uuid.uuid4(),
        news_ai_provider="openai",
        news_ai_model="claude-opus-4-7",
    )
    config = resolve_ai_config(settings, user_row)
    assert config.provider == "openai"
    assert config.model == DEFAULT_MODEL_BY_PROVIDER["openai"]
