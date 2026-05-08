"""Schemas for the per-user settings API.

PATCH semantics: every field is optional. To distinguish "not provided"
(leave value unchanged) from "set to nothing" we use Pydantic's
``model_dump(exclude_unset=True)`` in the router. For the secret-bearing
key, an explicit empty string clears the stored value; a non-empty
string replaces it. Null on ``news_ai_provider`` clears the override
back to env-var default; null on ``news_ai_model`` clears it back to the
provider's default model.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderChoice = Literal["claude", "openai", "none"]
EffectiveProvider = Literal["claude", "openai", "none"]


class UserSettingsRead(BaseModel):
    """Public view of settings — never returns the actual API key bytes.

    ``news_ai_enabled`` is the master switch; when False, summarization is
    off regardless of provider/key. ``effective_provider`` is what the
    news pipeline will use right now (``"none"`` when disabled), after
    applying user → env precedence. ``effective_model`` is the model the
    pipeline will use given the resolved provider; ``None`` when
    ``effective_provider`` is ``"none"``. ``available_models`` lists the
    selectable models per provider so the UI dropdown stays in sync with
    the backend's registry.
    """

    model_config = ConfigDict(from_attributes=True)

    news_ai_enabled: bool
    news_ai_provider: ProviderChoice | None
    news_ai_model: str | None
    effective_provider: EffectiveProvider
    effective_model: str | None
    api_key_configured: bool
    api_key_last4: str | None
    available_models: dict[str, list[str]]
    # User-tuned digest prompt; ``None`` when the user hasn't overridden
    # the built-in default. The News digest page can fetch the actual
    # default text via /api/v1/news/digest/default-prompt.
    digest_prompt: str | None
    updated_at: datetime | None


class UserSettingsUpdate(BaseModel):
    """PATCH payload. All fields optional; absent = unchanged."""

    model_config = ConfigDict(extra="forbid")

    news_ai_enabled: bool | None = None
    news_ai_provider: ProviderChoice | None = None
    news_ai_model: str | None = Field(default=None, max_length=64)
    api_key: str | None = Field(default=None, max_length=512)
    # Empty string clears the override (back to default). Cap matches a
    # generous prompt size; UI should enforce something smaller.
    digest_prompt: str | None = Field(default=None, max_length=4000)
