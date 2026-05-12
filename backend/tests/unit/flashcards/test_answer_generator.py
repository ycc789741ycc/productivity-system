"""Unit tests for the error-path branches of the AI answer generator.

The happy-path branches make live SDK calls and belong in a separate
integration test with proper HTTP mocking. The branches exercised here
are entirely synchronous logic that should fail fast and clearly.
"""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from productivity_system.flashcards.answer_generator import (
    AnswerGenerationError,
    generate_answer,
)
from productivity_system.user_settings.service import ResolvedAIConfig


async def test_empty_front_raises() -> None:
    config = ResolvedAIConfig(provider="claude", api_key=SecretStr("k"), model=None)
    with pytest.raises(AnswerGenerationError, match="empty"):
        await generate_answer(config, "   ")


async def test_overlong_front_raises() -> None:
    config = ResolvedAIConfig(provider="claude", api_key=SecretStr("k"), model=None)
    with pytest.raises(AnswerGenerationError, match="characters or fewer"):
        await generate_answer(config, "x" * 501)


async def test_provider_none_raises_with_settings_hint() -> None:
    config = ResolvedAIConfig(provider="none", api_key=None, model=None)
    with pytest.raises(AnswerGenerationError, match="Settings"):
        await generate_answer(config, "What is the capital of France?")


async def test_missing_key_raises_with_settings_hint() -> None:
    config = ResolvedAIConfig(provider="claude", api_key=None, model=None)
    with pytest.raises(AnswerGenerationError, match="Settings"):
        await generate_answer(config, "What is the capital of France?")
