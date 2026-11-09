from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base


class Flashcard(Base):
    __tablename__ = "flashcards"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    front: Mapped[str] = mapped_column(String(500), nullable=False)
    back: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")

    # Number of consecutive successful reviews so far. Increments on
    # "got_it", resets to 0 on "forgot". When this reaches
    # ``max_iterations`` the card auto-archives.
    iteration: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Per-card override of the iteration cap. Snapshot of the user's
    # default at creation time; can be edited later.
    max_iterations: Mapped[int] = mapped_column(Integer, nullable=False)

    # NULL means: no review scheduled — the card is archived. Otherwise
    # the card is due when this timestamp is <= now().
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Stamped when the card moves to the archive — either by completing
    # the iteration cap or by the user explicitly archiving it.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "max_iterations >= 1 AND max_iterations <= 100",
            name="ck_flashcards_max_iter_range",
        ),
        CheckConstraint("iteration >= 0", name="ck_flashcards_iteration_nonneg"),
        Index("ix_flashcards_owner_created", "owner_id", "created_at", "id"),
        Index("ix_flashcards_owner_due", "owner_id", "next_review_at"),
        Index("ix_flashcards_tags", "tags", postgresql_using="gin"),
    )


class FlashcardReview(Base):
    __tablename__ = "flashcard_reviews"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("flashcards.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "outcome IN ('got_it', 'forgot')",
            name="ck_flashcard_reviews_outcome",
        ),
        Index("ix_flashcard_reviews_owner_day", "owner_id", "reviewed_at"),
        Index("ix_flashcard_reviews_flashcard", "flashcard_id"),
    )


class FlashcardImport(Base):
    """One batch import, remembered by its idempotency key.

    A retried request with the same key returns the cards this import
    created instead of creating them again. ``request_hash`` tells a retry
    apart from a different request that reused the key.
    """

    __tablename__ = "flashcard_imports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Not foreign keys: a card deleted later simply drops out of a replay.
    flashcard_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "idempotency_key", name="uq_flashcard_imports_owner_key"),
    )
