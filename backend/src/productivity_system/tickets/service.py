import base64
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import and_, case, func, literal, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from productivity_system.knowledge.library import delete_materials_created_for_ticket
from productivity_system.tickets.events import TRACKED_FIELDS, TicketEventKind, get_field_changes
from productivity_system.tickets.lifecycle import (
    TicketPriority,
    TicketStatus,
    apply_transition,
)
from productivity_system.tickets.models import Ticket, TicketEvent

MAX_LIMIT = 100
DEFAULT_LIMIT = 50

# Done tickets older than this are considered archived. Implemented as a
# query-time predicate (rather than a stored ``archived`` column) so the
# state stays derived from a single source of truth — the lifecycle
# fields — and reopening a ticket automatically un-archives it.
ARCHIVE_AFTER = timedelta(days=7)

ArchiveFilter = Literal["active", "archived", "all"]
# "newest": newest first, paged by cursor. "due": open work by due date
# (soonest, so most overdue, first; no due date last; High before Low on
# ties), then Done/Failed newest first. "due" is one page only.
TicketSort = Literal["newest", "due"]


class CursorNotSupportedError(ValueError):
    """A cursor was sent with a sort that has only one page."""


_TERMINAL_STATUSES = (TicketStatus.DONE, TicketStatus.FAILED)


def _archived_predicate(threshold: datetime) -> ColumnElement[bool]:
    """A row is archived iff the user manually archived it (archived_at
    set) OR it reached a terminal state (Done or Failed) with a
    resolved_at that crossed the auto threshold. We require
    ``IS NOT NULL`` on the time columns so a NULL never sneaks into
    either bucket via three-valued logic."""
    return or_(
        Ticket.archived_at.is_not(None),
        and_(
            Ticket.status.in_(_TERMINAL_STATUSES),
            Ticket.resolved_at.is_not(None),
            Ticket.resolved_at <= threshold,
        ),
    )


def _escape_like(term: str) -> str:
    """Escape LIKE wildcards so a search for ``50%`` matches literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class CursorDecodeError(ValueError):
    pass


class InvalidParentError(ValueError):
    """Raised when a parent_id assignment violates ownership, identity, or
    cycle constraints."""


class InvalidOrderError(ValueError):
    """Raised when a new order names a ticket that is not one of the user's
    open (Open or Doing, unarchived) tickets."""


def encode_cursor(created_at: datetime, ticket_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{ticket_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = token + "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(padded.encode()).decode()
        ts_str, id_str = raw.split("|", 1)
        return datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise CursorDecodeError("Invalid cursor") from exc


@dataclass(frozen=True)
class TicketPage:
    items: list[Ticket]
    next_cursor: str | None
    total: int


async def list_tickets(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    cursor: str | None = None,
    limit: int = DEFAULT_LIMIT,
    archived: ArchiveFilter = "active",
    query: str | None = None,
    sort: TicketSort = "newest",
    sprint_id: uuid.UUID | None = None,
) -> TicketPage:
    limit = max(1, min(limit, MAX_LIMIT))
    if sort == "due" and cursor is not None:
        raise CursorNotSupportedError("cursor is not supported with sort=due")

    filters: list[ColumnElement[bool]] = [Ticket.owner_id == owner_id]
    if status is not None:
        filters.append(Ticket.status == status)
    if priority is not None:
        filters.append(Ticket.priority == priority)
    # Scoped by owner above, so another user's sprint id just matches nothing.
    if sprint_id is not None:
        filters.append(Ticket.sprint_id == sprint_id)
    if query:
        pattern = f"%{_escape_like(query)}%"
        filters.append(
            or_(
                Ticket.title.ilike(pattern, escape="\\"),
                Ticket.description.ilike(pattern, escape="\\"),
            )
        )

    if archived != "all":
        threshold = datetime.now(UTC) - ARCHIVE_AFTER
        predicate = _archived_predicate(threshold)
        filters.append(predicate if archived == "archived" else not_(predicate))

    total = (
        await db.execute(select(func.count()).select_from(Ticket).where(*filters))
    ).scalar_one()
    stmt = select(Ticket).where(*filters)

    if cursor is not None:
        cursor_ts, cursor_id = decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                Ticket.created_at < cursor_ts,
                and_(Ticket.created_at == cursor_ts, Ticket.id < cursor_id),
            )
        )

    if sort == "due":
        is_terminal = Ticket.status.in_(_TERMINAL_STATUSES)
        stmt = stmt.order_by(
            case((is_terminal, 1), else_=0),
            case((is_terminal, None), else_=Ticket.due_at).asc().nulls_last(),
            case(
                (is_terminal, 0),
                (Ticket.priority == TicketPriority.HIGH, 0),
                (Ticket.priority == TicketPriority.MEDIUM, 1),
                else_=2,
            ),
            Ticket.created_at.desc(),
            Ticket.id.desc(),
        ).limit(limit)
        rows = list((await db.execute(stmt)).scalars().all())
        return TicketPage(items=rows, next_cursor=None, total=total)

    stmt = stmt.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(limit + 1)
    rows = list((await db.execute(stmt)).scalars().all())

    next_cursor: str | None = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    return TicketPage(items=rows, next_cursor=next_cursor, total=total)


def _record_event(
    db: AsyncSession,
    ticket: Ticket,
    kind: TicketEventKind,
    *,
    from_status: TicketStatus | None = None,
    to_status: TicketStatus | None = None,
    changes: dict[str, dict[str, object]] | None = None,
) -> None:
    # The owner is the only account that can act on a ticket, so the actor
    # is always the owner. Timestamped in Python rather than by now(),
    # which is fixed per transaction and would tie events written together.
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            actor_user_id=ticket.owner_id,
            kind=kind.value,
            from_status=from_status.value if from_status else None,
            to_status=to_status.value if to_status else None,
            changes=changes,
            created_at=datetime.now(UTC),
        )
    )


def _tracked_values(ticket: Ticket) -> dict[str, object]:
    return {field: getattr(ticket, field) for field in TRACKED_FIELDS}


async def list_ticket_events(
    db: AsyncSession, ticket: Ticket, *, limit: int = 50
) -> list[TicketEvent]:
    """Newest first. Ownership is checked by the caller via ``get_ticket``."""
    stmt = (
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket.id)
        .order_by(TicketEvent.created_at.desc(), TicketEvent.id.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def _validate_owned_parent(
    db: AsyncSession,
    owner_id: uuid.UUID,
    parent_id: uuid.UUID,
) -> None:
    """Confirm parent_id refers to a ticket owned by the same user."""
    stmt = select(Ticket.id).where(Ticket.id == parent_id, Ticket.owner_id == owner_id)
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        raise InvalidParentError("Parent ticket does not exist")


async def _would_create_cycle(
    db: AsyncSession,
    owner_id: uuid.UUID,
    ticket_id: uuid.UUID,
    candidate_parent_id: uuid.UUID,
) -> bool:
    """Walk up from candidate_parent_id; if we hit ticket_id, accepting this
    parent would create a cycle. Self-parent is also reported as a cycle."""
    if ticket_id == candidate_parent_id:
        return True

    visited: set[uuid.UUID] = set()
    current: uuid.UUID | None = candidate_parent_id
    while current is not None:
        if current == ticket_id:
            return True
        if current in visited:
            # Defensive: an existing cycle (shouldn't happen with our checks)
            # would otherwise loop forever.
            return True
        visited.add(current)
        stmt = select(Ticket.parent_id).where(Ticket.id == current, Ticket.owner_id == owner_id)
        current = (await db.execute(stmt)).scalar_one_or_none()
    return False


async def create_ticket(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    title: str,
    description: str | None,
    priority: TicketPriority,
    parent_id: uuid.UUID | None = None,
    start_at: datetime | None = None,
    due_at: datetime | None = None,
    estimate_minutes: int | None = None,
) -> Ticket:
    if parent_id is not None:
        await _validate_owned_parent(db, owner_id, parent_id)

    # New tickets go to the bottom of the user's ranked list (ADR 0008).
    last_rank = (
        await db.execute(select(func.max(Ticket.rank)).where(Ticket.owner_id == owner_id))
    ).scalar_one()
    kwargs: dict[str, object] = {
        "owner_id": owner_id,
        "rank": (last_rank or 0) + 1,
        "title": title,
        "description": description,
        "priority": priority,
        "parent_id": parent_id,
        "due_at": due_at,
        "estimate_minutes": estimate_minutes,
    }
    if start_at is not None:
        kwargs["start_at"] = start_at

    ticket = Ticket(**kwargs)
    db.add(ticket)
    await db.flush()
    _record_event(
        db,
        ticket,
        TicketEventKind.CREATED,
        to_status=TicketStatus.OPEN,
        changes={"parent_id": {"from": None, "to": str(parent_id)}} if parent_id else None,
    )
    await db.flush()
    await db.refresh(ticket)
    return ticket


async def get_ticket(db: AsyncSession, owner_id: uuid.UUID, ticket_id: uuid.UUID) -> Ticket | None:
    stmt = select(Ticket).where(Ticket.id == ticket_id, Ticket.owner_id == owner_id)
    return (await db.execute(stmt)).scalar_one_or_none()


# Deeper than any real plan; stops the walk if a cycle ever slipped in.
MAX_ANCESTOR_DEPTH = 64


@dataclass(frozen=True)
class TicketAncestor:
    id: uuid.UUID
    title: str
    status: TicketStatus


async def get_ticket_ancestors(db: AsyncSession, ticket: Ticket) -> list[TicketAncestor]:
    """The ticket's parents, root first and the direct parent last, in one
    recursive query. Only the owner's tickets are followed."""
    if ticket.parent_id is None:
        return []
    chain = (
        select(Ticket.id, Ticket.parent_id, literal(1).label("depth"))
        .where(Ticket.id == ticket.parent_id, Ticket.owner_id == ticket.owner_id)
        .cte("ancestor_chain", recursive=True)
    )
    up = aliased(Ticket)
    chain = chain.union_all(
        select(up.id, up.parent_id, chain.c.depth + 1)
        .join(chain, up.id == chain.c.parent_id)
        .where(up.owner_id == ticket.owner_id, chain.c.depth < MAX_ANCESTOR_DEPTH)
    )
    stmt = (
        select(Ticket.id, Ticket.title, Ticket.status)
        .join(chain, Ticket.id == chain.c.id)
        .order_by(chain.c.depth.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [TicketAncestor(id=r.id, title=r.title, status=r.status) for r in rows]


async def update_ticket(
    db: AsyncSession,
    owner_id: uuid.UUID,
    ticket: Ticket,
    *,
    title: str | None = None,
    priority: TicketPriority | None = None,
    description: str | None = None,
    description_provided: bool = False,
    parent_id: uuid.UUID | None = None,
    parent_id_provided: bool = False,
    start_at: datetime | None = None,
    due_at: datetime | None = None,
    due_at_provided: bool = False,
    estimate_minutes: int | None = None,
    estimate_minutes_provided: bool = False,
) -> Ticket:
    before = _tracked_values(ticket)
    if title is not None:
        ticket.title = title
    if priority is not None:
        ticket.priority = priority
    if description_provided:
        ticket.description = description
    if start_at is not None:
        ticket.start_at = start_at
    if due_at_provided:
        ticket.due_at = due_at
    if estimate_minutes_provided:
        ticket.estimate_minutes = estimate_minutes
    if parent_id_provided:
        if parent_id is None:
            ticket.parent_id = None
        else:
            await _validate_owned_parent(db, owner_id, parent_id)
            if await _would_create_cycle(db, owner_id, ticket.id, parent_id):
                raise InvalidParentError("Cannot set parent: would create a cycle")
            ticket.parent_id = parent_id

    changes = get_field_changes(before, _tracked_values(ticket))
    if changes:
        _record_event(db, ticket, TicketEventKind.UPDATED, changes=changes)
    await db.flush()
    await db.refresh(ticket)
    return ticket


async def transition_ticket(db: AsyncSession, ticket: Ticket, target: TicketStatus) -> Ticket:
    result = apply_transition(ticket.status, target)
    _record_event(
        db,
        ticket,
        TicketEventKind.STATUS_CHANGED,
        from_status=ticket.status,
        to_status=result.new_status,
    )
    ticket.status = result.new_status
    ticket.resolved_at = result.resolved_at
    await db.flush()
    await db.refresh(ticket)
    return ticket


async def delete_ticket(db: AsyncSession, ticket: Ticket) -> None:
    """Deletes the ticket (subtasks become roots) and the materials created for
    it that nothing else uses (ADR 0012)."""
    await delete_materials_created_for_ticket(db, ticket.id)
    await db.delete(ticket)
    await db.flush()


async def set_archived(db: AsyncSession, ticket: Ticket, archived: bool) -> Ticket:
    """Manually mark a ticket archived/unarchived.

    Archive: stamp ``archived_at`` with the current time so it lands in
    the Archive bucket regardless of status. Unarchive: clear
    ``archived_at``; if the ticket would still be auto-archived (Done
    past the threshold), reopen it to Open so the user actually sees it
    leave the Archive view. The reopen path mirrors the lifecycle's own
    Done→Open transition (clears resolved_at).
    """
    if archived:
        ticket.archived_at = datetime.now(UTC)
        _record_event(db, ticket, TicketEventKind.ARCHIVED)
    else:
        ticket.archived_at = None
        _record_event(db, ticket, TicketEventKind.UNARCHIVED)
        if ticket.status in _TERMINAL_STATUSES:
            # Replay the lifecycle so the (status, resolved_at) pair
            # stays consistent with apply_transition's contract. Done
            # and Failed are both terminal states that auto-archive,
            # and both transition cleanly back to Open.
            transition_result = apply_transition(ticket.status, TicketStatus.OPEN)
            _record_event(
                db,
                ticket,
                TicketEventKind.STATUS_CHANGED,
                from_status=ticket.status,
                to_status=transition_result.new_status,
            )
            ticket.status = transition_result.new_status
            ticket.resolved_at = transition_result.resolved_at
    await db.flush()
    await db.refresh(ticket)
    return ticket


async def set_ticket_sprint(
    db: AsyncSession, ticket: Ticket, sprint_id: uuid.UUID | None
) -> Ticket:
    """Move a ticket into a sprint, or back to the backlog with None. The
    caller has checked the sprint belongs to the ticket's owner and is open."""
    if ticket.sprint_id == sprint_id:
        return ticket
    before = _tracked_values(ticket)
    ticket.sprint_id = sprint_id
    _record_event(
        db,
        ticket,
        TicketEventKind.UPDATED,
        changes=get_field_changes(before, _tracked_values(ticket)),
    )
    await db.flush()
    await db.refresh(ticket)
    return ticket


def get_open_predicate() -> ColumnElement[bool]:
    """Open or Doing and not archived: the tickets that can be ranked."""
    return and_(
        Ticket.status.in_((TicketStatus.OPEN, TicketStatus.DOING)),
        Ticket.archived_at.is_(None),
    )


async def set_ticket_order(
    db: AsyncSession, owner_id: uuid.UUID, ticket_ids: list[uuid.UUID]
) -> None:
    """Rank ``ticket_ids`` first, in that order, and every other open ticket
    after them in its existing order. Only open tickets are renumbered."""
    stmt = (
        select(Ticket)
        .where(Ticket.owner_id == owner_id, get_open_predicate())
        .order_by(Ticket.rank, Ticket.created_at, Ticket.id)
    )
    tickets = list((await db.execute(stmt)).scalars().all())
    by_id = {t.id: t for t in tickets}
    unknown = [str(i) for i in ticket_ids if i not in by_id]
    if unknown:
        raise InvalidOrderError(
            "Only open, unarchived tickets of yours can be ordered: " + ", ".join(unknown[:5])
        )
    listed = set(ticket_ids)
    ordered = [by_id[i] for i in ticket_ids] + [t for t in tickets if t.id not in listed]
    for position, ticket in enumerate(ordered, start=1):
        ticket.rank = position
    await db.flush()
