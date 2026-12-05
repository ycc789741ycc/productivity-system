import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens import ApiTokenScope, require_scope
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.db import get_session
from productivity_system.knowledge.library import (
    create_referenced_ticket_links,
    get_request_origin,
)
from productivity_system.sprints.models import Sprint
from productivity_system.tickets.comment_service import (
    create_ticket_comment,
    delete_ticket_comment,
    get_ticket_comment,
    list_ticket_comments,
    update_ticket_comment,
)
from productivity_system.tickets.lifecycle import (
    InvalidTransitionError,
    TicketPriority,
    TicketStatus,
)
from productivity_system.tickets.models import Ticket, TicketComment
from productivity_system.tickets.schemas import (
    TicketAncestorRead,
    TicketArchiveUpdate,
    TicketCommentCreate,
    TicketCommentListResponse,
    TicketCommentRead,
    TicketCommentUpdate,
    TicketCreate,
    TicketDetailRead,
    TicketEventListResponse,
    TicketEventRead,
    TicketListResponse,
    TicketRead,
    TicketStatsResponse,
    TicketStatusUpdate,
    TicketUpdate,
)
from productivity_system.tickets.service import (
    ArchiveFilter,
    CursorDecodeError,
    CursorNotSupportedError,
    InvalidParentError,
    TicketSort,
    create_ticket,
    delete_ticket,
    get_ticket,
    get_ticket_ancestors,
    list_ticket_events,
    list_tickets,
    set_archived,
    transition_ticket,
    update_ticket,
)
from productivity_system.tickets.stats_service import get_stats

# Longest period the stats endpoint accepts: a quarter.
MAX_STATS_PERIOD = timedelta(days=93)

router = APIRouter(prefix="/tickets", tags=["tickets"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
# Routes a personal API token may call (ADRs 0003, 0007). Delete takes
# UserDep, so only a signed-in browser can delete a ticket.
TicketReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.TICKETS_READ))]
TicketWriterDep = Annotated[User, Depends(require_scope(ApiTokenScope.TICKETS_WRITE))]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TicketRead)
async def create_ticket_endpoint(
    payload: TicketCreate, request: Request, db: DbDep, current_user: TicketWriterDep
) -> TicketRead:
    try:
        ticket = await create_ticket(
            db,
            current_user.id,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            parent_id=payload.parent_id,
            start_at=payload.start_at,
            due_at=payload.due_at,
            estimate_minutes=payload.estimate_minutes,
        )
    except InvalidParentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    # A description that references a material links it (ADR 0012).
    await create_referenced_ticket_links(
        db, current_user.id, ticket.id, ticket.description, get_request_origin(request)
    )
    return TicketRead.model_validate(ticket)


@router.get("", response_model=TicketListResponse)
async def list_tickets_endpoint(
    db: DbDep,
    current_user: TicketReaderDep,
    status_filter: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: Annotated[TicketPriority | None, Query()] = None,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    archived: Annotated[ArchiveFilter, Query()] = "active",
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[TicketSort, Query()] = "newest",
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
) -> TicketListResponse:
    try:
        page = await list_tickets(
            db,
            current_user.id,
            status=status_filter,
            priority=priority,
            cursor=cursor,
            limit=limit,
            archived=archived,
            query=q.strip() if q else None,
            sort=sort,
            sprint_id=sprint_id,
        )
    except (CursorDecodeError, CursorNotSupportedError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return TicketListResponse(
        items=[TicketRead.model_validate(t) for t in page.items],
        next_cursor=page.next_cursor,
        total=page.total,
    )


# Declared before "/{ticket_id}" so "stats" is never parsed as a ticket id.
@router.get("/stats", response_model=TicketStatsResponse)
async def get_ticket_stats_endpoint(
    db: DbDep,
    current_user: TicketReaderDep,
    start: Annotated[datetime, Query()],
    end: Annotated[datetime, Query()],
    sprint_id: Annotated[uuid.UUID | None, Query()] = None,
) -> TicketStatsResponse:
    """Progress over ``[start, end)``. Both need a UTC offset, so the
    caller's local day and week boundaries survive the trip. With
    ``sprint_id`` the plan is that sprint's tickets (ADR 0008)."""
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start and end need a UTC offset",
        )
    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end must be after start"
        )
    if end - start > MAX_STATS_PERIOD:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"period must be at most {MAX_STATS_PERIOD.days} days",
        )
    if sprint_id is not None:
        owned = (
            await db.execute(
                select(Sprint.id).where(Sprint.id == sprint_id, Sprint.owner_id == current_user.id)
            )
        ).scalar_one_or_none()
        if owned is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sprint not found")
    stats = await get_stats(db, current_user.id, start=start, end=end, sprint_id=sprint_id)
    return TicketStatsResponse.model_validate(stats)


@router.get("/{ticket_id}", response_model=TicketDetailRead)
async def get_ticket_endpoint(
    ticket_id: uuid.UUID, db: DbDep, current_user: TicketReaderDep
) -> TicketDetailRead:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    ancestors = await get_ticket_ancestors(db, ticket)
    return TicketDetailRead(
        **TicketRead.model_validate(ticket).model_dump(),
        ancestors=[TicketAncestorRead.model_validate(a) for a in ancestors],
    )


@router.get("/{ticket_id}/events", response_model=TicketEventListResponse)
async def list_ticket_events_endpoint(
    ticket_id: uuid.UUID, db: DbDep, current_user: TicketReaderDep
) -> TicketEventListResponse:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    events = await list_ticket_events(db, ticket)
    return TicketEventListResponse(items=[TicketEventRead.model_validate(e) for e in events])


@router.patch("/{ticket_id}", response_model=TicketRead)
async def update_ticket_endpoint(
    ticket_id: uuid.UUID,
    payload: TicketUpdate,
    request: Request,
    db: DbDep,
    current_user: TicketWriterDep,
) -> TicketRead:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    data = payload.model_dump(exclude_unset=True)

    try:
        ticket = await update_ticket(
            db,
            current_user.id,
            ticket,
            title=data.get("title"),
            priority=data.get("priority"),
            description=data.get("description"),
            description_provided="description" in data,
            parent_id=data.get("parent_id"),
            parent_id_provided="parent_id" in data,
            start_at=data.get("start_at"),
            due_at=data.get("due_at"),
            due_at_provided="due_at" in data,
            estimate_minutes=data.get("estimate_minutes"),
            estimate_minutes_provided="estimate_minutes" in data,
        )
    except InvalidParentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    if "description" in data:
        await create_referenced_ticket_links(
            db, current_user.id, ticket.id, ticket.description, get_request_origin(request)
        )
    return TicketRead.model_validate(ticket)


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket_endpoint(
    ticket_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    await delete_ticket(db, ticket)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{ticket_id}/archive", response_model=TicketRead)
async def archive_ticket_endpoint(
    ticket_id: uuid.UUID,
    payload: TicketArchiveUpdate,
    db: DbDep,
    current_user: TicketWriterDep,
) -> TicketRead:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    ticket = await set_archived(db, ticket, payload.archived)
    return TicketRead.model_validate(ticket)


@router.put("/{ticket_id}/status", response_model=TicketRead)
async def transition_status(
    ticket_id: uuid.UUID,
    payload: TicketStatusUpdate,
    db: DbDep,
    current_user: TicketWriterDep,
) -> TicketRead:
    ticket = await get_ticket(db, current_user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    try:
        ticket = await transition_ticket(db, ticket, payload.status)
    except InvalidTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return TicketRead.model_validate(ticket)


# Comments are cookie-only: no token scope reaches them, so ChatGPT can
# neither read nor write them (ADR 0010).


async def _get_owned_ticket(db: AsyncSession, user: User, ticket_id: uuid.UUID) -> Ticket:
    ticket = await get_ticket(db, user.id, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


async def _get_owned_comment(
    db: AsyncSession, user: User, ticket_id: uuid.UUID, ticket_comment_id: uuid.UUID
) -> TicketComment:
    ticket = await _get_owned_ticket(db, user, ticket_id)
    comment = await get_ticket_comment(db, ticket, ticket_comment_id)
    if comment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    return comment


@router.get("/{ticket_id}/comments", response_model=TicketCommentListResponse)
async def list_ticket_comments_endpoint(
    ticket_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> TicketCommentListResponse:
    ticket = await _get_owned_ticket(db, current_user, ticket_id)
    comments = await list_ticket_comments(db, ticket)
    return TicketCommentListResponse(items=[TicketCommentRead.model_validate(c) for c in comments])


@router.post(
    "/{ticket_id}/comments",
    status_code=status.HTTP_201_CREATED,
    response_model=TicketCommentRead,
)
async def create_ticket_comment_endpoint(
    ticket_id: uuid.UUID, payload: TicketCommentCreate, db: DbDep, current_user: UserDep
) -> TicketCommentRead:
    ticket = await _get_owned_ticket(db, current_user, ticket_id)
    comment = await create_ticket_comment(db, ticket, payload.body)
    return TicketCommentRead.model_validate(comment)


@router.patch("/{ticket_id}/comments/{ticket_comment_id}", response_model=TicketCommentRead)
async def update_ticket_comment_endpoint(
    ticket_id: uuid.UUID,
    ticket_comment_id: uuid.UUID,
    payload: TicketCommentUpdate,
    db: DbDep,
    current_user: UserDep,
) -> TicketCommentRead:
    comment = await _get_owned_comment(db, current_user, ticket_id, ticket_comment_id)
    comment = await update_ticket_comment(db, comment, payload.body)
    return TicketCommentRead.model_validate(comment)


@router.delete("/{ticket_id}/comments/{ticket_comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket_comment_endpoint(
    ticket_id: uuid.UUID, ticket_comment_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    comment = await _get_owned_comment(db, current_user, ticket_id, ticket_comment_id)
    await delete_ticket_comment(db, comment)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
