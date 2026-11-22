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

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Bounds for the weekly capacity, in estimated hours (one week holds 168).
MIN_WEEKLY_CAPACITY_HOURS = 1
MAX_WEEKLY_CAPACITY_HOURS = 168
# Bounds for the sprint length, in weeks (ADR 0008). Unset means one week.
MIN_SPRINT_LENGTH_WEEKS = 1
MAX_SPRINT_LENGTH_WEEKS = 4

ProviderChoice = Literal["claude", "openai", "vllm", "none"]
EffectiveProvider = Literal["claude", "openai", "vllm", "none"]
# Providers with a ``/models`` catalog the dropdown can list.
CatalogProvider = Literal["claude", "openai"]


class UserSettingsRead(BaseModel):
    """Public view of settings — never returns the actual API key bytes.

    ``news_ai_enabled`` is the master switch; when False, AI features are
    off regardless of provider/key. ``effective_provider`` is what
    flashcard answer generation will use right now (``"none"`` when disabled), after
    applying user → env precedence. ``effective_model`` is the model the
    pipeline will use given the resolved provider; ``None`` when
    ``effective_provider`` is ``"none"``. ``available_models`` lists the
    selectable models per provider so the UI dropdown stays in sync with
    the backend's registry; ``default_models`` names the model each
    provider uses when ``news_ai_model`` is unset.
    """

    model_config = ConfigDict(from_attributes=True)

    news_ai_enabled: bool
    news_ai_provider: ProviderChoice | None
    news_ai_model: str | None
    # Only meaningful when news_ai_provider == "vllm"; None otherwise.
    news_ai_base_url: str | None
    effective_provider: EffectiveProvider
    effective_model: str | None
    api_key_configured: bool
    api_key_last4: str | None
    available_models: dict[str, list[str]]
    default_models: dict[str, str]
    # Estimated hours per normal week; None = not set.
    weekly_capacity_hours: int | None
    # Weeks each new sprint lasts; None = not set, which means one.
    sprint_length_weeks: int | None
    updated_at: datetime | None


class UserSettingsUpdate(BaseModel):
    """PATCH payload. All fields optional; absent = unchanged."""

    model_config = ConfigDict(extra="forbid")

    news_ai_enabled: bool | None = None
    news_ai_provider: ProviderChoice | None = None
    news_ai_model: str | None = Field(default=None, max_length=64)
    # Endpoint for the "vllm" provider. None/"" clears it back to unset.
    news_ai_base_url: str | None = Field(default=None, max_length=512)
    api_key: str | None = Field(default=None, max_length=512)
    # None clears it back to "not set".
    weekly_capacity_hours: int | None = Field(
        default=None, ge=MIN_WEEKLY_CAPACITY_HOURS, le=MAX_WEEKLY_CAPACITY_HOURS
    )
    # None clears it back to the one-week default. Sprints already planned
    # keep their length.
    sprint_length_weeks: int | None = Field(
        default=None, ge=MIN_SPRINT_LENGTH_WEEKS, le=MAX_SPRINT_LENGTH_WEEKS
    )

    @field_validator("news_ai_base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if not value:
            return value
        stripped = value.strip()
        if not (stripped.startswith("http://") or stripped.startswith("https://")):
            raise ValueError("base URL must start with http:// or https://")
        return stripped


class ProviderModelsRequest(BaseModel):
    """Ask for ``provider``'s model list, optionally with an unsaved key.

    ``api_key`` is the key typed into the form but not saved yet; it is
    used for one live lookup and never stored. Without it the saved key
    for that provider (or the server's env key) is used, through the
    cache. ``is_refresh`` bypasses a fresh cache entry.
    """

    model_config = ConfigDict(extra="forbid")

    provider: CatalogProvider
    api_key: str | None = Field(default=None, max_length=512)
    is_refresh: bool = False


class ProviderModelsRead(BaseModel):
    """A provider's model list for the settings dropdown.

    ``models`` is never empty. ``source`` says whether it came from the
    provider just now (``live``), from the cache (``cache``) or from the
    built-in registry (``fallback``). ``error`` is set when a live lookup
    was attempted and failed — the list is then the cache or registry.
    """

    provider: CatalogProvider
    models: list[str]
    default_model: str
    source: Literal["live", "cache", "fallback"]
    error: str | None
