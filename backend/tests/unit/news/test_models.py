"""Unit tests for the model registry helpers in ``news.summarizer.models``."""

from __future__ import annotations

import pytest

from productivity_system.news.summarizer.models import (
    DEFAULT_MODEL_BY_PROVIDER,
    OPENAI_REASONING_TOKEN_HEADROOM,
    get_effective_model,
    get_openai_chat_params,
    is_model_for_provider,
    is_openai_reasoning_model,
)


@pytest.mark.parametrize(
    ("model", "is_reasoning"),
    [
        ("gpt-6-luna", True),
        ("gpt-6.1-sol", True),
        ("gpt-5", True),
        ("gpt-5.4-mini", True),
        ("gpt-10-future", True),
        ("o3", True),
        ("o4-mini", True),
        ("gpt-4o-mini", False),
        ("gpt-4.1", False),
        ("gpt-3.5-turbo", False),
        ("chatgpt-4o-latest", False),
    ],
)
def test_is_openai_reasoning_model(model: str, is_reasoning: bool) -> None:
    assert is_openai_reasoning_model(model) is is_reasoning


def test_reasoning_model_params_omit_temperature_and_add_headroom() -> None:
    params = get_openai_chat_params("gpt-6-luna", max_output_tokens=600, temperature=0.2)
    assert "temperature" not in params
    assert "max_tokens" not in params
    assert params["max_completion_tokens"] == 600 + OPENAI_REASONING_TOKEN_HEADROOM
    assert params["reasoning_effort"] == "low"


def test_chat_model_params_keep_temperature() -> None:
    params = get_openai_chat_params("gpt-4o-mini", max_output_tokens=600, temperature=0.2)
    assert params == {"max_completion_tokens": 600, "temperature": 0.2}


@pytest.mark.parametrize(
    ("provider", "model", "expected"),
    [
        ("claude", "claude-opus-5-5", True),
        ("claude", "gpt-6-luna", False),
        ("openai", "gpt-6-luna", True),
        ("openai", "o3", True),
        ("openai", "claude-opus-5-5", False),
        ("vllm", "anything", False),
    ],
)
def test_is_model_for_provider(provider: str, model: str, expected: bool) -> None:
    assert is_model_for_provider(provider, model) is expected


def test_effective_model_keeps_matching_user_model() -> None:
    assert get_effective_model("openai", "gpt-6-astra") == "gpt-6-astra"


@pytest.mark.parametrize("model", [None, "", "claude-opus-5-5"])
def test_effective_model_falls_back_to_default(model: str | None) -> None:
    assert get_effective_model("openai", model) == DEFAULT_MODEL_BY_PROVIDER["openai"]


def test_effective_model_passes_vllm_through_and_none_to_none() -> None:
    assert get_effective_model("vllm", "my-local-llama") == "my-local-llama"
    assert get_effective_model("none", "gpt-6-luna") is None
