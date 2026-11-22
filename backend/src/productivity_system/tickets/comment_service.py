"""Comments the owner leaves on a ticket. Ownership of the ticket is
checked by the caller via ``get_ticket``; every query here also filters
on the owner so a comment never leaks across accounts."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.tickets.models import Ticket, TicketComment

# The detail page shows a ticket's whole discussion; this cap only guards
# against an unbounded response.
MAX_COMMENTS = 500


async def list_ticket_comments(db: AsyncSession, ticket: Ticket) -> list[TicketComment]:
    """Newest first."""
    stmt = (
        select(TicketComment)
        .where(TicketComment.ticket_id == ticket.id, TicketComment.owner_id == ticket.owner_id)
        .order_by(TicketComment.created_at.desc(), TicketComment.id.desc())
        .limit(MAX_COMMENTS)
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_ticket_comment(
    db: AsyncSession, ticket: Ticket, ticket_comment_id: uuid.UUID
) -> TicketComment | None:
    stmt = select(TicketComment).where(
        TicketComment.id == ticket_comment_id,
        TicketComment.ticket_id == ticket.id,
        TicketComment.owner_id == ticket.owner_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_ticket_comment(db: AsyncSession, ticket: Ticket, body: str) -> TicketComment:
    # Timestamped in Python: now() is fixed per transaction, which would
    # tie comments written together and make "edited" undetectable.
    now = datetime.now(UTC)
    comment = TicketComment(
        ticket_id=ticket.id, owner_id=ticket.owner_id, body=body, created_at=now, updated_at=now
    )
    db.add(comment)
    await db.flush()
    return comment


async def update_ticket_comment(
    db: AsyncSession, comment: TicketComment, body: str
) -> TicketComment:
    if comment.body != body:
        comment.body = body
        comment.updated_at = datetime.now(UTC)
        await db.flush()
    return comment


async def delete_ticket_comment(db: AsyncSession, comment: TicketComment) -> None:
    await db.delete(comment)
    await db.flush()
