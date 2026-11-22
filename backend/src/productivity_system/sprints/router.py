"""Sprint, backlog and proposal routes (ADR 0008).

Token access: reads take ``tickets:read`` and creating a proposal takes
``tickets:write``, so ChatGPT can look and suggest. Everything that changes
a plan (sprints, membership, order, applying a proposal) is cookie-only:
only the signed-in user commits to a sprint.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens import ApiTokenScope, require_scope
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.db import get_session
from productivity_system.sprints.models import Sprint, SprintPlanProposal, SprintStatus
from productivity_system.sprints.schemas import (
    BacklogOrderUpdate,
    BacklogResponse,
    ForecastRead,
    ProposalApply,
    ProposalApplyResponse,
    ProposalCreate,
    ProposalRead,
    SprintCloseResponse,
    SprintCreate,
    SprintListResponse,
    SprintOverviewRead,
    SprintRead,
    SprintTicketsResponse,
    SprintUpdate,
)
from productivity_system.sprints.service import (
    InvalidProposalError,
    SprintConflictError,
    add_ticket_to_sprint,
    apply_proposal,
    close_sprint,
    create_proposal,
    create_sprint,
    dismiss_proposal,
    get_history,
    get_one_sprint_read,
    get_pending_proposal,
    get_proposal,
    get_proposal_read,
    get_sprint,
    get_sprint_by_status,
    get_sprint_forecast,
    get_sprint_reads,
    get_sprint_settings,
    list_backlog,
    list_sprint_tickets,
    list_sprints,
    remove_ticket_from_sprint,
    start_sprint,
    update_sprint,
)
from productivity_system.tickets.models import Ticket
from productivity_system.tickets.service import InvalidOrderError, get_ticket, set_ticket_order

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
ReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.TICKETS_READ))]
WriterDep = Annotated[User, Depends(require_scope(ApiTokenScope.TICKETS_WRITE))]

sprints_router = APIRouter(prefix="/sprints", tags=["sprints"])
backlog_router = APIRouter(prefix="/backlog", tags=["sprints"])
proposals_router = APIRouter(prefix="/sprint-proposals", tags=["sprints"])


def _conflict(exc: SprintConflictError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _unprocessable(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


async def _require_sprint(db: AsyncSession, user: User, sprint_id: uuid.UUID) -> Sprint:
    sprint = await get_sprint(db, user.id, sprint_id)
    if sprint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sprint not found")
    return sprint


async def _require_ticket(db: AsyncSession, user: User, ticket_id: uuid.UUID) -> Ticket:
    ticket = await get_ticket(db, user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


async def _require_proposal(
    db: AsyncSession, user: User, proposal_id: uuid.UUID
) -> SprintPlanProposal:
    proposal = await get_proposal(db, user.id, proposal_id)
    if proposal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found")
    return proposal


@backlog_router.get("", response_model=BacklogResponse)
async def get_backlog_endpoint(db: DbDep, current_user: ReaderDep) -> BacklogResponse:
    items = await list_backlog(db, current_user.id)
    return BacklogResponse(
        items=items,
        total_hours=sum(t.estimate_minutes or 0 for t in items) / 60,
        unestimated_count=sum(1 for t in items if t.estimate_minutes is None),
    )


@backlog_router.put("/order", status_code=status.HTTP_204_NO_CONTENT)
async def update_backlog_order_endpoint(
    payload: BacklogOrderUpdate, db: DbDep, current_user: UserDep
) -> Response:
    try:
        await set_ticket_order(db, current_user.id, payload.ticket_ids)
    except InvalidOrderError as exc:
        raise _unprocessable(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Declared before "/{sprint_id}" so "overview" is never parsed as an id.
@sprints_router.get("/overview", response_model=SprintOverviewRead)
async def get_overview_endpoint(db: DbDep, current_user: ReaderDep) -> SprintOverviewRead:
    active = await get_sprint_by_status(db, current_user.id, SprintStatus.ACTIVE)
    planned = await get_sprint_by_status(db, current_user.id, SprintStatus.PLANNED)
    history = await get_history(db, current_user.id)
    length_weeks, capacity = await get_sprint_settings(db, current_user.id)
    forecast = await get_sprint_forecast(db, current_user.id, planned)
    reads = {
        r.id: r for r in await get_sprint_reads(db, [*history, *([planned] if planned else [])])
    }
    return SprintOverviewRead(
        active=reads[active.id] if active else None,
        planned=reads[planned.id] if planned else None,
        sprint_length_weeks=length_weeks,
        weekly_capacity_hours=capacity,
        forecast=ForecastRead.model_validate(forecast),
        history=[reads[s.id] for s in history],
    )


@sprints_router.get("", response_model=SprintListResponse)
async def list_sprints_endpoint(
    db: DbDep,
    current_user: ReaderDep,
    status_filter: Annotated[SprintStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> SprintListResponse:
    sprints = await list_sprints(db, current_user.id, status=status_filter, limit=limit)
    return SprintListResponse(items=await get_sprint_reads(db, sprints))


@sprints_router.post("", status_code=status.HTTP_201_CREATED, response_model=SprintRead)
async def create_sprint_endpoint(
    payload: SprintCreate, db: DbDep, current_user: UserDep
) -> SprintRead:
    try:
        sprint = await create_sprint(
            db, current_user.id, start_at=payload.start_at, goal=payload.goal
        )
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return await get_one_sprint_read(db, sprint)


@sprints_router.get("/{sprint_id}", response_model=SprintRead)
async def get_sprint_endpoint(
    sprint_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> SprintRead:
    return await get_one_sprint_read(db, await _require_sprint(db, current_user, sprint_id))


@sprints_router.patch("/{sprint_id}", response_model=SprintRead)
async def update_sprint_endpoint(
    sprint_id: uuid.UUID, payload: SprintUpdate, db: DbDep, current_user: UserDep
) -> SprintRead:
    sprint = await _require_sprint(db, current_user, sprint_id)
    try:
        sprint = await update_sprint(db, sprint, payload.model_dump(exclude_unset=True))
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return await get_one_sprint_read(db, sprint)


@sprints_router.post("/{sprint_id}/start", response_model=SprintRead)
async def start_sprint_endpoint(
    sprint_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> SprintRead:
    sprint = await _require_sprint(db, current_user, sprint_id)
    try:
        sprint = await start_sprint(db, current_user.id, sprint)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return await get_one_sprint_read(db, sprint)


@sprints_router.post("/{sprint_id}/close", response_model=SprintCloseResponse)
async def close_sprint_endpoint(
    sprint_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> SprintCloseResponse:
    sprint = await _require_sprint(db, current_user, sprint_id)
    try:
        closed, following, moved = await close_sprint(db, current_user.id, sprint)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    closed_read, next_read = await get_sprint_reads(db, [closed, following])
    return SprintCloseResponse(closed=closed_read, next=next_read, moved_ticket_count=moved)


@sprints_router.get("/{sprint_id}/tickets", response_model=SprintTicketsResponse)
async def list_sprint_tickets_endpoint(
    sprint_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> SprintTicketsResponse:
    sprint = await _require_sprint(db, current_user, sprint_id)
    return SprintTicketsResponse(items=await list_sprint_tickets(db, sprint))


@sprints_router.put("/{sprint_id}/tickets/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_sprint_ticket_endpoint(
    sprint_id: uuid.UUID, ticket_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    sprint = await _require_sprint(db, current_user, sprint_id)
    ticket = await _require_ticket(db, current_user, ticket_id)
    try:
        await add_ticket_to_sprint(db, sprint, ticket)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@sprints_router.delete("/{sprint_id}/tickets/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_sprint_ticket_endpoint(
    sprint_id: uuid.UUID, ticket_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    """Back to the backlog; the ticket itself is untouched."""
    sprint = await _require_sprint(db, current_user, sprint_id)
    ticket = await _require_ticket(db, current_user, ticket_id)
    try:
        await remove_ticket_from_sprint(db, sprint, ticket)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@sprints_router.post(
    "/{sprint_id}/proposals", status_code=status.HTTP_201_CREATED, response_model=ProposalRead
)
async def create_proposal_endpoint(
    sprint_id: uuid.UUID, payload: ProposalCreate, db: DbDep, current_user: WriterDep
) -> ProposalRead:
    """Store a suggestion for the user to review; it changes nothing."""
    sprint = await _require_sprint(db, current_user, sprint_id)
    try:
        proposal = await create_proposal(db, current_user.id, sprint, payload)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidProposalError as exc:
        raise _unprocessable(exc) from exc
    return await get_proposal_read(db, current_user.id, proposal)


@sprints_router.get("/{sprint_id}/proposals/pending", response_model=ProposalRead | None)
async def get_pending_proposal_endpoint(
    sprint_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> ProposalRead | None:
    sprint = await _require_sprint(db, current_user, sprint_id)
    proposal = await get_pending_proposal(db, sprint)
    return await get_proposal_read(db, current_user.id, proposal) if proposal else None


@proposals_router.post("/{proposal_id}/apply", response_model=ProposalApplyResponse)
async def apply_proposal_endpoint(
    proposal_id: uuid.UUID, payload: ProposalApply, db: DbDep, current_user: UserDep
) -> ProposalApplyResponse:
    proposal = await _require_proposal(db, current_user, proposal_id)
    try:
        created, skipped = await apply_proposal(db, current_user.id, proposal, payload)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidProposalError as exc:
        raise _unprocessable(exc) from exc
    return ProposalApplyResponse(
        proposal=await get_proposal_read(db, current_user.id, proposal),
        created_ticket_ids=created,
        skipped_entries=skipped,
    )


@proposals_router.post("/{proposal_id}/dismiss", response_model=ProposalRead)
async def dismiss_proposal_endpoint(
    proposal_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> ProposalRead:
    proposal = await _require_proposal(db, current_user, proposal_id)
    try:
        await dismiss_proposal(db, proposal)
    except SprintConflictError as exc:
        raise _conflict(exc) from exc
    return await get_proposal_read(db, current_user.id, proposal)
