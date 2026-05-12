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
    func,
)
from sqlalchemy.dialects.postgresql import UUID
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
    )
