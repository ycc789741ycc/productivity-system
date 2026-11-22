from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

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
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base

# Bounds of a capacity adjustment, either way: 100 hours.
MAX_ADJUSTMENT_MINUTES = 6000


class SprintStatus(enum.StrEnum):
    PLANNED = "Planned"
    ACTIVE = "Active"
    CLOSED = "Closed"


class ProposalStatus(enum.StrEnum):
    PENDING = "Pending"
    APPLIED = "Applied"
    DISMISSED = "Dismissed"


class Sprint(Base):
    """A timebox tickets are pulled into from the backlog (ADR 0008).

    The ``*_minutes`` snapshots are taken when the sprint starts (forecast,
    committed) and closes (done), so later edits to tickets never rewrite
    the history the next forecast is computed from.
    """

    __tablename__ = "sprints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    goal: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[SprintStatus] = mapped_column(
        SAEnum(
            SprintStatus,
            name="sprint_status",
            values_callable=lambda enum_: [member.value for member in enum_],
        ),
        nullable=False,
        default=SprintStatus.PLANNED,
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Exclusive: the first moment after the sprint.
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    forecast_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    committed_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    done_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Set only when the user accepts one, for this sprint alone.
    capacity_adjustment_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capacity_adjustment_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "number", name="uq_sprints_owner_number"),
        CheckConstraint("end_at > start_at", name="ck_sprints_end_after_start"),
        CheckConstraint(
            f"capacity_adjustment_minutes BETWEEN -{MAX_ADJUSTMENT_MINUTES} "
            f"AND {MAX_ADJUSTMENT_MINUTES}",
            name="ck_sprints_capacity_adjustment_minutes",
        ),
        Index(
            "uq_sprints_owner_planned",
            "owner_id",
            unique=True,
            postgresql_where=text("status = 'Planned'"),
        ),
        Index(
            "uq_sprints_owner_active",
            "owner_id",
            unique=True,
            postgresql_where=text("status = 'Active'"),
        ),
    )


class SprintPlanProposal(Base):
    """A sprint plan ChatGPT suggested. Nothing in it takes effect until the
    user applies it in the app (ADR 0008)."""

    __tablename__ = "sprint_plan_proposals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    sprint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sprints.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[ProposalStatus] = mapped_column(
        SAEnum(
            ProposalStatus,
            name="sprint_proposal_status",
            values_callable=lambda enum_: [member.value for member in enum_],
        ),
        nullable=False,
        default=ProposalStatus.PENDING,
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    capacity_adjustment_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capacity_adjustment_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # The ordered suggestion, as ProposalEntry dicts (see schemas).
    entries: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_sprint_plan_proposals_sprint_created", "sprint_id", "created_at"),)
