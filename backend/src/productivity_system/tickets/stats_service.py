"""Loads a user's tickets as ``TicketFacts`` and computes their stats."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.tickets.lifecycle import TicketStatus
from productivity_system.tickets.models import Ticket, TicketEvent
from productivity_system.tickets.stats import Period, TicketFacts, TicketStats, get_ticket_stats
from productivity_system.user_settings import get_user_settings_row


async def get_ticket_facts(db: AsyncSession, owner_id: uuid.UUID) -> list[TicketFacts]:
    """Every ticket the user owns, with when it first and last entered Doing.

    All of them, not just the period's: the leaf test, goals and the
    eight-week history all reach outside the period, and one user's
    tickets are few enough to read in one query.
    """
    doing = (
        select(
            TicketEvent.ticket_id,
            func.min(TicketEvent.created_at).label("first_doing_at"),
            func.max(TicketEvent.created_at).label("last_doing_at"),
        )
        .where(TicketEvent.to_status == TicketStatus.DOING.value)
        .group_by(TicketEvent.ticket_id)
        .subquery()
    )
    stmt = (
        select(
            Ticket.id,
            Ticket.title,
            Ticket.status,
            Ticket.priority,
            Ticket.parent_id,
            Ticket.start_at,
            Ticket.due_at,
            Ticket.resolved_at,
            Ticket.estimate_minutes,
            Ticket.archived_at,
            Ticket.sprint_id,
            doing.c.first_doing_at,
            doing.c.last_doing_at,
        )
        .outerjoin(doing, doing.c.ticket_id == Ticket.id)
        .where(Ticket.owner_id == owner_id)
    )
    rows = (await db.execute(stmt)).all()
    return [
        TicketFacts(
            ticket_id=row.id,
            title=row.title,
            status=row.status,
            priority=row.priority,
            parent_id=row.parent_id,
            start_at=row.start_at,
            due_at=row.due_at,
            resolved_at=row.resolved_at,
            estimate_minutes=row.estimate_minutes,
            is_archived=row.archived_at is not None,
            first_doing_at=row.first_doing_at,
            last_doing_at=row.last_doing_at,
            sprint_id=row.sprint_id,
        )
        for row in rows
    ]


async def get_stats(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    start: datetime,
    end: datetime,
    now: datetime | None = None,
    sprint_id: uuid.UUID | None = None,
) -> TicketStats:
    facts = await get_ticket_facts(db, owner_id)
    user_settings = await get_user_settings_row(db, owner_id)
    return get_ticket_stats(
        facts,
        Period(start=start, end=end),
        now=now or datetime.now(UTC),
        weekly_capacity_hours=user_settings.weekly_capacity_hours if user_settings else None,
        sprint_id=sprint_id,
    )
