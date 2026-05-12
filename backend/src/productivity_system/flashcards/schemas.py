from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from productivity_system.flashcards.lifecycle import (
    MAX_MAX_ITERATIONS,
    MIN_MAX_ITERATIONS,
    ReviewOutcome,
)


class FlashcardCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=10_000)
    # Optional: defaults to the user's flashcard_default_iterations
    # (which itself defaults to 5) when not supplied.
    max_iterations: int | None = Field(default=None, ge=MIN_MAX_ITERATIONS, le=MAX_MAX_ITERATIONS)


class FlashcardUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str | None = Field(default=None, min_length=1, max_length=500)
    back: str | None = Field(default=None, min_length=1, max_length=10_000)
    max_iterations: int | None = Field(default=None, ge=MIN_MAX_ITERATIONS, le=MAX_MAX_ITERATIONS)

    @model_validator(mode="before")
    @classmethod
    def _forbid_null(cls, data: Any) -> Any:
        # All editable fields are non-nullable. An explicit `null` is a
        # validation error; absence means "leave unchanged" via
        # model_dump(exclude_unset=True).
        if isinstance(data, dict):
            for field in ("front", "back", "max_iterations"):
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


class FlashcardDueResponse(BaseModel):
    items: list[FlashcardRead]
    total: int


class GenerateAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: str = Field(min_length=1, max_length=500)


class GenerateAnswerResponse(BaseModel):
    back: str
