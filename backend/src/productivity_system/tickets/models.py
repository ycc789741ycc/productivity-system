from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
    select,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from productivity_system.db import Base
from productivity_system.tickets.estimate import ESTIMATE_MINUTES
from productivity_system.tickets.lifecycle import TicketPriority, TicketStatus


class TicketComment(Base):
    """A note the owner leaves on a ticket. Cascades with its ticket.

    Declared before ``Ticket`` so the ticket's ``comment_count`` can count
    these rows in the same SELECT that loads the ticket."""

    __tablename__ = "ticket_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_ticket_comments_ticket_created", "ticket_id", "created_at"),
        CheckConstraint("length(btrim(body)) > 0", name="ck_ticket_comments_body_not_blank"),
    )


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[TicketStatus] = mapped_column(
        SAEnum(
            TicketStatus,
            name="ticket_status",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=TicketStatus.OPEN,
    )
    priority: Mapped[TicketPriority] = mapped_column(
        SAEnum(
            TicketPriority,
            name="ticket_priority",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=TicketPriority.MEDIUM,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set explicitly when the user archives a ticket from the UI. Independent
    # of ``resolved_at``: a ticket is in the Archive bucket when *either*
    # archived_at is set, or status=Done has aged past the auto threshold.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Hierarchy: a child references its parent. Roots have parent_id = None.
    # ON DELETE SET NULL implements the "promote children to root" semantics.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tickets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    parent: Mapped[Ticket | None] = relationship(
        back_populates="children",
        remote_side="Ticket.id",
        foreign_keys=lambda: [Ticket.parent_id],
    )
    children: Mapped[list[Ticket]] = relationship(
        back_populates="parent",
        foreign_keys=lambda: [Ticket.parent_id],
    )

    # Scheduled timeline (independent from status lifecycle): start_at drives
    # the Gantt bar's left edge; due_at is optional and may be open-ended.
    start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Optional time estimate, one of ESTIMATE_MINUTES. Stored in whole
    # minutes so half an hour needs no fractional column. NULL = not
    # estimated, which the progress metrics keep apart from zero.
    estimate_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    # The sprint the ticket is planned into; NULL = in the backlog. A closed
    # sprint keeps its tickets so its history stays countable (ADR 0008).
    sprint_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sprints.id", ondelete="SET NULL", name="fk_tickets_sprint_id"),
        nullable=True,
        index=True,
    )
    # Position in the user's one ranked list: the backlog and each sprint
    # show their tickets in this order. Lower is higher priority.
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # Read-only: counted in the SELECT that loads the ticket, so the board
    # can show it without a query per card.
    comment_count: Mapped[int] = column_property(
        select(func.count(TicketComment.id))
        .where(TicketComment.ticket_id == id)
        .correlate_except(TicketComment)
        .scalar_subquery()
    )

    __table_args__ = (
        Index("ix_tickets_owner_rank", "owner_id", "rank"),
        Index("ix_tickets_owner_created", "owner_id", "created_at", "id"),
        CheckConstraint(
            f"estimate_minutes IN ({', '.join(str(m) for m in ESTIMATE_MINUTES)})",
            name="ck_tickets_estimate_minutes",
        ),
    )


class TicketEvent(Base):
    """One entry in a ticket's history. Cascades with its ticket."""

    __tablename__ = "ticket_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    changes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_ticket_events_ticket_created", "ticket_id", "created_at"),)
