"""Sprints, the backlog and sprint plan proposals (ADR 0008).

Rules:

- A user has at most one Planned and one Active sprint; Closed ones are
  history. Sprints never overlap, and each new one lasts the user's sprint
  length (one week unless changed in Settings).
- The backlog is every open (Open or Doing, unarchived) leaf ticket that is
  in no sprint, or still sits in a closed one (a ticket reopened later).
- Closing a sprint snapshots its Done hours and moves its unfinished
  tickets straight into the next sprint, planning one if there is none.
- A proposal changes nothing by itself; applying it is the user's act.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import String, cast, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from productivity_system.sprints.forecast import (
    HISTORY_SPRINTS,
    ClosedSprintFacts,
    Forecast,
    get_forecast,
    get_weeks,
)
from productivity_system.sprints.models import (
    ProposalStatus,
    Sprint,
    SprintPlanProposal,
    SprintStatus,
)
from productivity_system.sprints.schemas import (
    BacklogTicketRead,
    ProposalApply,
    ProposalCreate,
    ProposalEntry,
    ProposalEntryRead,
    ProposalRead,
    SprintRead,
    dump_entries,
)
from productivity_system.tickets.lifecycle import TicketStatus
from productivity_system.tickets.models import Ticket, TicketEvent
from productivity_system.tickets.schemas import TicketRead
from productivity_system.tickets.service import (
    create_ticket,
    get_open_predicate,
    set_ticket_order,
    set_ticket_sprint,
)
from productivity_system.user_settings import get_user_settings_row

DEFAULT_SPRINT_LENGTH_WEEKS = 1
MAX_LISTED_TICKETS = 500


class SprintConflictError(ValueError):
    """The request breaks a sprint rule given the sprint's current state."""


class InvalidProposalError(ValueError):
    """A proposal names tickets the user doesn't have open."""


@dataclass(frozen=True)
class SprintTotals:
    ticket_count: int = 0
    open_ticket_count: int = 0
    unestimated_count: int = 0
    scope_minutes: int = 0
    done_minutes: int = 0


def _is_leaf() -> ColumnElement[bool]:
    child = aliased(Ticket)
    return ~exists().where(child.parent_id == Ticket.id)


def _hours(minutes: int | None) -> float | None:
    return minutes / 60 if minutes is not None else None


async def get_sprint(db: AsyncSession, owner_id: uuid.UUID, sprint_id: uuid.UUID) -> Sprint | None:
    stmt = select(Sprint).where(Sprint.id == sprint_id, Sprint.owner_id == owner_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_sprint_by_status(
    db: AsyncSession, owner_id: uuid.UUID, status: SprintStatus
) -> Sprint | None:
    stmt = select(Sprint).where(Sprint.owner_id == owner_id, Sprint.status == status)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_sprint_settings(db: AsyncSession, owner_id: uuid.UUID) -> tuple[int, int | None]:
    """The user's sprint length in weeks and weekly capacity hours."""
    row = await get_user_settings_row(db, owner_id)
    if row is None:
        return DEFAULT_SPRINT_LENGTH_WEEKS, None
    return row.sprint_length_weeks or DEFAULT_SPRINT_LENGTH_WEEKS, row.weekly_capacity_hours


async def get_sprint_totals(
    db: AsyncSession, sprint_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, SprintTotals]:
    """Live counts and hours over each sprint's leaf tickets."""
    if not sprint_ids:
        return {}
    is_open = Ticket.status.in_((TicketStatus.OPEN, TicketStatus.DOING))
    stmt = (
        select(
            Ticket.sprint_id,
            func.count(),
            func.count().filter(is_open),
            func.count().filter(Ticket.estimate_minutes.is_(None)),
            func.coalesce(func.sum(Ticket.estimate_minutes), 0),
            func.coalesce(
                func.sum(Ticket.estimate_minutes).filter(Ticket.status == TicketStatus.DONE), 0
            ),
        )
        .where(Ticket.sprint_id.in_(sprint_ids), _is_leaf())
        .group_by(Ticket.sprint_id)
    )
    totals: dict[uuid.UUID, SprintTotals] = {}
    for sprint_id, count, open_count, unestimated, scope, done in (await db.execute(stmt)).all():
        totals[sprint_id] = SprintTotals(
            ticket_count=count,
            open_ticket_count=open_count,
            unestimated_count=unestimated,
            scope_minutes=int(scope),
            done_minutes=int(done),
        )
    return totals


def get_sprint_read(sprint: Sprint, totals: SprintTotals) -> SprintRead:
    return SprintRead(
        id=sprint.id,
        number=sprint.number,
        goal=sprint.goal,
        status=sprint.status,
        start_at=sprint.start_at,
        end_at=sprint.end_at,
        forecast_hours=_hours(sprint.forecast_minutes),
        committed_hours=_hours(sprint.committed_minutes),
        done_hours=_hours(sprint.done_minutes),
        capacity_adjustment_hours=_hours(sprint.capacity_adjustment_minutes),
        capacity_adjustment_note=sprint.capacity_adjustment_note,
        started_at=sprint.started_at,
        closed_at=sprint.closed_at,
        ticket_count=totals.ticket_count,
        open_ticket_count=totals.open_ticket_count,
        unestimated_count=totals.unestimated_count,
        scope_hours=totals.scope_minutes / 60,
        done_now_hours=totals.done_minutes / 60,
    )


async def get_sprint_reads(db: AsyncSession, sprints: Sequence[Sprint]) -> list[SprintRead]:
    totals = await get_sprint_totals(db, [s.id for s in sprints])
    return [get_sprint_read(s, totals.get(s.id, SprintTotals())) for s in sprints]


async def get_one_sprint_read(db: AsyncSession, sprint: Sprint) -> SprintRead:
    return (await get_sprint_reads(db, [sprint]))[0]


async def list_sprints(
    db: AsyncSession, owner_id: uuid.UUID, *, status: SprintStatus | None = None, limit: int = 50
) -> list[Sprint]:
    """Newest first."""
    stmt = select(Sprint).where(Sprint.owner_id == owner_id)
    if status is not None:
        stmt = stmt.where(Sprint.status == status)
    stmt = stmt.order_by(Sprint.number.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())


async def create_sprint(
    db: AsyncSession, owner_id: uuid.UUID, *, start_at: datetime, goal: str | None
) -> Sprint:
    planned = await get_sprint_by_status(db, owner_id, SprintStatus.PLANNED)
    if planned is not None:
        raise SprintConflictError(f"Sprint {planned.number} is already planned")
    last = (
        await db.execute(
            select(Sprint)
            .where(Sprint.owner_id == owner_id)
            .order_by(Sprint.number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if last is not None and start_at < last.end_at:
        raise SprintConflictError(
            f"A sprint can't start before Sprint {last.number} ends ({last.end_at.isoformat()})"
        )
    return await _add_sprint(db, owner_id, start_at=start_at, goal=goal, last=last)


async def _add_sprint(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    start_at: datetime,
    goal: str | None,
    last: Sprint | None,
) -> Sprint:
    weeks, _capacity = await get_sprint_settings(db, owner_id)
    sprint = Sprint(
        owner_id=owner_id,
        number=(last.number if last else 0) + 1,
        goal=goal,
        status=SprintStatus.PLANNED,
        start_at=start_at,
        end_at=start_at + timedelta(weeks=weeks),
    )
    db.add(sprint)
    await db.flush()
    await db.refresh(sprint)
    return sprint


async def update_sprint(db: AsyncSession, sprint: Sprint, changes: dict[str, Any]) -> Sprint:
    if sprint.status == SprintStatus.CLOSED:
        raise SprintConflictError("A closed sprint can't be changed")
    if "goal" in changes:
        goal = changes["goal"]
        sprint.goal = (goal.strip() or None) if isinstance(goal, str) else None
    if "capacity_adjustment_minutes" in changes:
        sprint.capacity_adjustment_minutes = changes["capacity_adjustment_minutes"]
        if changes["capacity_adjustment_minutes"] is None:
            sprint.capacity_adjustment_note = None
    if "capacity_adjustment_note" in changes:
        sprint.capacity_adjustment_note = changes["capacity_adjustment_note"]
    await db.flush()
    await db.refresh(sprint)
    return sprint


async def get_closed_facts(db: AsyncSession, owner_id: uuid.UUID) -> list[ClosedSprintFacts]:
    """The user's closed sprints, oldest first."""
    stmt = (
        select(Sprint)
        .where(Sprint.owner_id == owner_id, Sprint.status == SprintStatus.CLOSED)
        .order_by(Sprint.number)
    )
    return [
        ClosedSprintFacts(start_at=s.start_at, end_at=s.end_at, done_minutes=s.done_minutes or 0)
        for s in (await db.execute(stmt)).scalars().all()
    ]


async def get_sprint_forecast(
    db: AsyncSession, owner_id: uuid.UUID, sprint: Sprint | None
) -> Forecast:
    """For ``sprint``, or for a next sprint of the user's length when None."""
    length_weeks, capacity = await get_sprint_settings(db, owner_id)
    return get_forecast(
        await get_closed_facts(db, owner_id),
        sprint_weeks=get_weeks(sprint.start_at, sprint.end_at) if sprint else length_weeks,
        weekly_capacity_hours=capacity,
        adjustment_minutes=sprint.capacity_adjustment_minutes if sprint else None,
    )


async def start_sprint(db: AsyncSession, owner_id: uuid.UUID, sprint: Sprint) -> Sprint:
    if sprint.status != SprintStatus.PLANNED:
        raise SprintConflictError(f"Sprint {sprint.number} is {sprint.status.value}, not Planned")
    active = await get_sprint_by_status(db, owner_id, SprintStatus.ACTIVE)
    if active is not None:
        raise SprintConflictError(f"Close Sprint {active.number} before starting another")
    forecast = await get_sprint_forecast(db, owner_id, sprint)
    totals = (await get_sprint_totals(db, [sprint.id])).get(sprint.id, SprintTotals())
    sprint.status = SprintStatus.ACTIVE
    sprint.started_at = datetime.now(UTC)
    sprint.committed_minutes = totals.scope_minutes
    sprint.forecast_minutes = (
        round(forecast.forecast_hours * 60) if forecast.forecast_hours is not None else None
    )
    await db.flush()
    await db.refresh(sprint)
    return sprint


async def close_sprint(
    db: AsyncSession, owner_id: uuid.UUID, sprint: Sprint
) -> tuple[Sprint, Sprint, int]:
    """Close the active sprint. Returns it, the next sprint and how many
    unfinished tickets moved into the next one."""
    if sprint.status != SprintStatus.ACTIVE:
        raise SprintConflictError(f"Sprint {sprint.number} is {sprint.status.value}, not Active")
    totals = (await get_sprint_totals(db, [sprint.id])).get(sprint.id, SprintTotals())
    sprint.status = SprintStatus.CLOSED
    sprint.closed_at = datetime.now(UTC)
    sprint.done_minutes = totals.done_minutes
    await db.flush()

    following = await get_sprint_by_status(db, owner_id, SprintStatus.PLANNED)
    if following is None:
        following = await _add_sprint(db, owner_id, start_at=sprint.end_at, goal=None, last=sprint)

    unfinished_stmt = select(Ticket).where(
        Ticket.sprint_id == sprint.id,
        Ticket.status.in_((TicketStatus.OPEN, TicketStatus.DOING)),
    )
    unfinished = list((await db.execute(unfinished_stmt)).scalars().all())
    for ticket in unfinished:
        await set_ticket_sprint(db, ticket, following.id)
    await db.refresh(sprint)
    return sprint, following, len(unfinished)


async def get_history(db: AsyncSession, owner_id: uuid.UUID) -> list[Sprint]:
    """The last HISTORY_SPRINTS closed sprints and the active one, oldest first."""
    closed = await list_sprints(db, owner_id, status=SprintStatus.CLOSED, limit=HISTORY_SPRINTS)
    active = await get_sprint_by_status(db, owner_id, SprintStatus.ACTIVE)
    return list(reversed(closed)) + ([active] if active else [])


def _get_listed_ticket(ticket: Ticket, parent_title: str | None) -> BacklogTicketRead:
    data = TicketRead.model_validate(ticket).model_dump()
    return BacklogTicketRead(**data, parent_title=parent_title)


async def _list_tickets_with_parents(
    db: AsyncSession, *conditions: ColumnElement[bool]
) -> list[BacklogTicketRead]:
    parent = aliased(Ticket)
    stmt = (
        select(Ticket, parent.title)
        .outerjoin(parent, parent.id == Ticket.parent_id)
        .where(_is_leaf(), *conditions)
        .order_by(Ticket.rank, Ticket.created_at, Ticket.id)
        .limit(MAX_LISTED_TICKETS)
    )
    return [_get_listed_ticket(t, title) for t, title in (await db.execute(stmt)).all()]


async def list_backlog(db: AsyncSession, owner_id: uuid.UUID) -> list[BacklogTicketRead]:
    in_closed_sprint = exists().where(
        Sprint.id == Ticket.sprint_id, Sprint.status == SprintStatus.CLOSED
    )
    return await _list_tickets_with_parents(
        db,
        Ticket.owner_id == owner_id,
        get_open_predicate(),
        or_(Ticket.sprint_id.is_(None), in_closed_sprint),
    )


async def list_sprint_tickets(db: AsyncSession, sprint: Sprint) -> list[BacklogTicketRead]:
    items = await _list_tickets_with_parents(
        db, Ticket.owner_id == sprint.owner_id, Ticket.sprint_id == sprint.id
    )
    carried = await _get_carried_ticket_ids(db, [t.id for t in items])
    return [t.model_copy(update={"is_carried_over": t.id in carried}) for t in items]


async def _get_carried_ticket_ids(
    db: AsyncSession, ticket_ids: Sequence[uuid.UUID]
) -> set[uuid.UUID]:
    """Tickets whose history shows a move out of a sprint that is now closed."""
    if not ticket_ids:
        return set()
    from_sprint = TicketEvent.changes["sprint_id"]["from"].astext
    stmt = (
        select(TicketEvent.ticket_id)
        .join(Sprint, cast(Sprint.id, String) == from_sprint)
        .where(TicketEvent.ticket_id.in_(ticket_ids), Sprint.status == SprintStatus.CLOSED)
        .distinct()
    )
    return set((await db.execute(stmt)).scalars().all())


def _require_open_sprint(sprint: Sprint) -> None:
    if sprint.status == SprintStatus.CLOSED:
        raise SprintConflictError(f"Sprint {sprint.number} is closed")


def _is_open_ticket(ticket: Ticket) -> bool:
    return ticket.status in (TicketStatus.OPEN, TicketStatus.DOING) and ticket.archived_at is None


async def add_ticket_to_sprint(db: AsyncSession, sprint: Sprint, ticket: Ticket) -> Ticket:
    _require_open_sprint(sprint)
    if not _is_open_ticket(ticket):
        raise SprintConflictError("Only Open or Doing, unarchived tickets can join a sprint")
    return await set_ticket_sprint(db, ticket, sprint.id)


async def remove_ticket_from_sprint(db: AsyncSession, sprint: Sprint, ticket: Ticket) -> Ticket:
    _require_open_sprint(sprint)
    if ticket.sprint_id != sprint.id:
        raise SprintConflictError(f"The ticket isn't in Sprint {sprint.number}")
    return await set_ticket_sprint(db, ticket, None)


async def _get_open_tickets(
    db: AsyncSession, owner_id: uuid.UUID, ticket_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Ticket]:
    if not ticket_ids:
        return {}
    stmt = select(Ticket).where(
        Ticket.owner_id == owner_id, Ticket.id.in_(ticket_ids), get_open_predicate()
    )
    return {t.id: t for t in (await db.execute(stmt)).scalars().all()}


async def create_proposal(
    db: AsyncSession, owner_id: uuid.UUID, sprint: Sprint, payload: ProposalCreate
) -> SprintPlanProposal:
    """Store a proposal, replacing any pending one for the same sprint."""
    _require_open_sprint(sprint)
    ids = [e.ticket_id for e in payload.entries if e.ticket_id is not None]
    found = await _get_open_tickets(db, owner_id, ids)
    unknown = [str(i) for i in ids if i not in found]
    if unknown:
        raise InvalidProposalError(
            "These are not open, unarchived tickets of the user: " + ", ".join(unknown[:5])
        )
    now = datetime.now(UTC)
    for older in await _list_pending(db, sprint.id):
        older.status = ProposalStatus.DISMISSED
        older.resolved_at = now
    proposal = SprintPlanProposal(
        owner_id=owner_id,
        sprint_id=sprint.id,
        status=ProposalStatus.PENDING,
        summary=payload.summary,
        capacity_adjustment_minutes=payload.capacity_adjustment_minutes,
        capacity_adjustment_note=payload.capacity_adjustment_note,
        entries=dump_entries(payload.entries),
        created_at=now,
    )
    db.add(proposal)
    await db.flush()
    await db.refresh(proposal)
    return proposal


async def _list_pending(db: AsyncSession, sprint_id: uuid.UUID) -> list[SprintPlanProposal]:
    stmt = select(SprintPlanProposal).where(
        SprintPlanProposal.sprint_id == sprint_id,
        SprintPlanProposal.status == ProposalStatus.PENDING,
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_pending_proposal(db: AsyncSession, sprint: Sprint) -> SprintPlanProposal | None:
    stmt = (
        select(SprintPlanProposal)
        .where(
            SprintPlanProposal.sprint_id == sprint.id,
            SprintPlanProposal.status == ProposalStatus.PENDING,
        )
        .order_by(SprintPlanProposal.created_at.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_proposal(
    db: AsyncSession, owner_id: uuid.UUID, proposal_id: uuid.UUID
) -> SprintPlanProposal | None:
    stmt = select(SprintPlanProposal).where(
        SprintPlanProposal.id == proposal_id, SprintPlanProposal.owner_id == owner_id
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def _get_entries(proposal: SprintPlanProposal) -> list[ProposalEntry]:
    return [ProposalEntry.model_validate(e) for e in proposal.entries]


async def get_proposal_read(
    db: AsyncSession, owner_id: uuid.UUID, proposal: SprintPlanProposal
) -> ProposalRead:
    entries = _get_entries(proposal)
    ids = [e.ticket_id for e in entries if e.ticket_id is not None]
    parent = aliased(Ticket)
    rows = (
        await db.execute(
            select(Ticket, parent.title)
            .outerjoin(parent, parent.id == Ticket.parent_id)
            .where(Ticket.owner_id == owner_id, Ticket.id.in_(ids))
        )
    ).all()
    tickets = {t.id: _get_listed_ticket(t, title) for t, title in rows}
    return ProposalRead(
        id=proposal.id,
        sprint_id=proposal.sprint_id,
        status=proposal.status,
        summary=proposal.summary,
        capacity_adjustment_hours=_hours(proposal.capacity_adjustment_minutes),
        capacity_adjustment_note=proposal.capacity_adjustment_note,
        entries=[
            ProposalEntryRead(
                ticket_id=e.ticket_id,
                new_ticket=e.new_ticket,
                is_in_sprint=e.is_in_sprint,
                reasons=e.reasons,
                ticket=tickets.get(e.ticket_id) if e.ticket_id else None,
                is_missing=e.ticket_id is not None and e.ticket_id not in tickets,
            )
            for e in entries
        ],
        created_at=proposal.created_at,
        resolved_at=proposal.resolved_at,
    )


def _require_pending(proposal: SprintPlanProposal) -> None:
    if proposal.status != ProposalStatus.PENDING:
        raise SprintConflictError(f"This proposal was already {proposal.status.value.lower()}")


async def apply_proposal(
    db: AsyncSession,
    owner_id: uuid.UUID,
    proposal: SprintPlanProposal,
    choice: ProposalApply,
) -> tuple[list[uuid.UUID], list[int]]:
    """Apply the accepted parts. Returns created ticket ids and the indexes of
    accepted entries whose ticket is gone or no longer open."""
    _require_pending(proposal)
    sprint = await get_sprint(db, owner_id, proposal.sprint_id)
    if sprint is None:
        raise SprintConflictError("The proposal's sprint no longer exists")
    _require_open_sprint(sprint)
    entries = _get_entries(proposal)
    if any(i >= len(entries) for i in choice.accepted_entries):
        raise InvalidProposalError(f"accepted_entries must be below {len(entries)}")

    accepted = sorted(choice.accepted_entries)
    existing = await _get_open_tickets(
        db, owner_id, [eid for i in accepted if (eid := entries[i].ticket_id) is not None]
    )
    created: list[uuid.UUID] = []
    skipped: list[int] = []
    ordered: list[uuid.UUID] = []
    for index in accepted:
        entry = entries[index]
        if entry.new_ticket is not None:
            new = entry.new_ticket
            ticket = await create_ticket(
                db,
                owner_id,
                title=new.title,
                description=new.description,
                priority=new.priority,
                due_at=new.due_at,
                estimate_minutes=new.estimate_minutes,
            )
            created.append(ticket.id)
        else:
            found = existing.get(entry.ticket_id) if entry.ticket_id else None
            if found is None:
                skipped.append(index)
                continue
            ticket = found
        target = sprint.id if entry.is_in_sprint else None
        if entry.is_in_sprint or ticket.sprint_id == sprint.id:
            await set_ticket_sprint(db, ticket, target)
        ordered.append(ticket.id)
    if ordered:
        await set_ticket_order(db, owner_id, ordered)

    if choice.is_adjustment_accepted and proposal.capacity_adjustment_minutes is not None:
        sprint.capacity_adjustment_minutes = proposal.capacity_adjustment_minutes
        sprint.capacity_adjustment_note = proposal.capacity_adjustment_note
    proposal.status = ProposalStatus.APPLIED
    proposal.resolved_at = datetime.now(UTC)
    await db.flush()
    await db.refresh(proposal)
    return created, skipped


async def dismiss_proposal(db: AsyncSession, proposal: SprintPlanProposal) -> None:
    _require_pending(proposal)
    proposal.status = ProposalStatus.DISMISSED
    proposal.resolved_at = datetime.now(UTC)
    await db.flush()
    await db.refresh(proposal)
