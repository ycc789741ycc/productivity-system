from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator


class SubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    source_url: AnyHttpUrl
    # Top-K cap for the most recent articles to keep per fetch.
    max_articles: int = Field(default=20, ge=1, le=200)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name cannot be blank")
        return stripped


class SubscriptionUpdate(BaseModel):
    """PATCH payload for editing a subscription. All fields optional."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    max_articles: int | None = Field(default=None, ge=1, le=200)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("name cannot be blank")
        return stripped


class SubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_url: str
    max_articles: int
    created_at: datetime
    updated_at: datetime
    last_fetched_at: datetime | None
    last_error: str | None


class SubscriptionListResponse(BaseModel):
    items: list[SubscriptionRead]
    ai_provider: str
    ai_model: str | None


class PostRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subscription_id: uuid.UUID
    url: str
    title: str
    excerpt: str | None
    summary_bullets: list[str]
    published_at: datetime | None
    fetched_at: datetime


class SubscriptionDetailResponse(BaseModel):
    subscription: SubscriptionRead
    posts: list[PostRead]
    ai_provider: str
    ai_model: str | None


class RefreshResponse(BaseModel):
    subscription_id: uuid.UUID
    new_post_count: int
    skipped_count: int
    error: str | None


class DigestRead(BaseModel):
    """Latest cross-subscription digest for the user."""

    model_config = ConfigDict(from_attributes=True)

    content: str
    generated_at: datetime
    # Echo back the prompt that was active so the UI can populate the
    # editor without a second round-trip. ``is_default`` distinguishes
    # "user explicitly set this prompt" from "we used the built-in".
    prompt: str
    is_default_prompt: bool
