from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from productivity_system.flashcards.lifecycle import (
    MAX_MAX_ITERATIONS,
    MIN_MAX_ITERATIONS,
    ReviewOutcome,
)

MAX_TAGS = 20
MAX_TAG_LENGTH = 50
# Cards one batch import may carry. Bounds the request (each back is up to
# 10,000 characters) and the work done in one transaction.
MAX_BATCH_CARDS = 50
# Sent in the Idempotency-Key header: long enough to be unique per import,
# and limited to characters that are safe to store and compare.
IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9._:-]{8,128}$"


def _normalize_tags(tags: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for raw in tags:
        t = raw.strip().lower()
        if not t:
            raise ValueError("Tag must not be empty or whitespace-only")
        if len(t) > MAX_TAG_LENGTH:
            raise ValueError(f"Tag exceeds {MAX_TAG_LENGTH} characters")
        seen[t] = None
    if len(seen) > MAX_TAGS:
        raise ValueError(f"A card may have at most {MAX_TAGS} tags")
    return list(seen)


class FlashcardCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=10_000)
    # Optional: defaults to the user's flashcard_default_iterations
    # (which itself defaults to 5) when not supplied.
    max_iterations: int | None = Field(default=None, ge=MIN_MAX_ITERATIONS, le=MAX_MAX_ITERATIONS)
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, v: list[str]) -> list[str]:
        return _normalize_tags(v)


class FlashcardBatchCreate(BaseModel):
    """Several cards, created together or not at all."""

    model_config = ConfigDict(extra="forbid")
    cards: list[FlashcardCreate] = Field(min_length=1, max_length=MAX_BATCH_CARDS)


class FlashcardUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str | None = Field(default=None, min_length=1, max_length=500)
    back: str | None = Field(default=None, min_length=1, max_length=10_000)
    max_iterations: int | None = Field(default=None, ge=MIN_MAX_ITERATIONS, le=MAX_MAX_ITERATIONS)
    tags: list[str] | None = Field(default=None)

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return _normalize_tags(v)

    @model_validator(mode="before")
    @classmethod
    def _forbid_null(cls, data: Any) -> Any:
        # All editable scalar fields are non-nullable. An explicit `null` is a
        # validation error; absence means "leave unchanged" via
        # model_dump(exclude_unset=True).
        if isinstance(data, dict):
            for field in ("front", "back", "max_iterations", "tags"):
                if field in data and data[field] is None:
                    raise ValueError(f"{field} must not be null")
        return data


class FlashcardReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: ReviewOutcome


class FlashcardArchiveUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archived: bool


class FlashcardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    front: str
    back: str
    tags: list[str]
    iteration: int
    max_iterations: int
    next_review_at: datetime | None
    last_reviewed_at: datetime | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FlashcardListResponse(BaseModel):
    items: list[FlashcardRead]
    next_cursor: str | None
    # Count of all cards matching the filters, not just this page.
    total: int


class FlashcardBatchResponse(BaseModel):
    items: list[FlashcardRead]
    # True when this answers a retry: the cards were created by an earlier
    # request with the same Idempotency-Key, and nothing new was created.
    is_replay: bool


class FlashcardDueResponse(BaseModel):
    items: list[FlashcardRead]
    total: int


class GenerateAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=500)


class GenerateAnswerResponse(BaseModel):
    back: str


class DailyTagStats(BaseModel):
    date: str
    total_reviews: int
    got_it_count: int
    forgot_count: int
    unique_cards: int


class TagStats(BaseModel):
    tag: str
    days: list[DailyTagStats]
    total_reviews: int
    got_it_count: int
    streak: int


class DailyStats(BaseModel):
    date: str
    total_reviews: int
    got_it_count: int
    forgot_count: int


class OverallStats(BaseModel):
    """Every review in the window counted once, whatever the card's tags."""

    days: list[DailyStats]
    total_reviews: int
    got_it_count: int
    forgot_count: int
    streak: int
    # Cards that reached their last step (auto-archived) inside the window.
    completed_count: int


class FlashcardStatsResponse(BaseModel):
    tags: list[TagStats]
    overall: OverallStats
    window_days: int = 7


class FlashcardTagsResponse(BaseModel):
    tags: list[str]
