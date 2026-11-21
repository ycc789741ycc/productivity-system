"""The AI call inputs every caller works from."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import SecretStr

from productivity_system.config import AIProvider


@dataclass(frozen=True)
class ResolvedAIConfig:
    """Final AI-call inputs after env + user-override resolution."""

    provider: AIProvider
    api_key: SecretStr | None  # None means: AI is unavailable
    model: str | None  # None when provider is "none"; concrete model otherwise
    # Only set (and only meaningful) when provider == "vllm".
    base_url: str | None = None
