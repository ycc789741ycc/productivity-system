import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens import ApiTokenScope, require_scope
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session
from productivity_system.flashcards.answer_generator import (
    AnswerGenerationError,
    generate_answer,
)
from productivity_system.flashcards.lifecycle import InvalidReviewError
from productivity_system.flashcards.schemas import (
    IDEMPOTENCY_KEY_PATTERN,
    FlashcardArchiveUpdate,
    FlashcardBatchCreate,
    FlashcardBatchResponse,
    FlashcardCreate,
    FlashcardDueResponse,
    FlashcardListResponse,
    FlashcardRead,
    FlashcardReviewRequest,
    FlashcardStatsResponse,
    FlashcardTagsResponse,
    FlashcardUpdate,
    GenerateAnswerRequest,
    GenerateAnswerResponse,
)
from productivity_system.flashcards.service import (
    ArchiveFilter,
    CursorDecodeError,
    IdempotencyKeyReusedError,
    ImportInProgressError,
    NewFlashcard,
    create_flashcard,
    create_flashcard_batch,
    delete_flashcard,
    get_flashcard,
    list_due_flashcards,
    list_flashcards,
    list_tags,
    review_flashcard,
    set_archived,
    update_flashcard,
)
from productivity_system.flashcards.stats_service import get_stats
from productivity_system.user_settings.service import get_or_none, resolve_ai_config

router = APIRouter(prefix="/flashcards", tags=["flashcards"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
# The two routes a personal API token may call (ADR 0003). Every other route
# here takes UserDep, which accepts the session cookie only.
CardCreatorDep = Annotated[User, Depends(require_scope(ApiTokenScope.FLASHCARDS_CREATE))]
TagReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.FLASHCARDS_TAGS_READ))]
IdempotencyKeyDep = Annotated[str, Header(alias="Idempotency-Key", pattern=IDEMPOTENCY_KEY_PATTERN)]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=FlashcardRead)
async def create_flashcard_endpoint(
    payload: FlashcardCreate, db: DbDep, current_user: UserDep
) -> FlashcardRead:
    card = await create_flashcard(
        db,
        current_user.id,
        front=payload.front,
        back=payload.back,
        max_iterations=payload.max_iterations,
        tags=payload.tags,
    )
    return FlashcardRead.model_validate(card)


@router.post(
    "/batch",
    status_code=status.HTTP_201_CREATED,
    response_model=FlashcardBatchResponse,
    responses={200: {"description": "A retry: the cards an earlier request created"}},
)
async def create_flashcard_batch_endpoint(
    payload: FlashcardBatchCreate,
    response: Response,
    db: DbDep,
    current_user: CardCreatorDep,
    idempotency_key: IdempotencyKeyDep,
) -> FlashcardBatchResponse:
    """Create up to 50 cards in one transaction: all of them, or none.

    An invalid card fails the whole request with 422, its index in the
    error's ``loc``. Sending the same Idempotency-Key and body again returns
    the first result with 200 and creates nothing.
    """
    cards = [
        NewFlashcard(
            front=card.front,
            back=card.back,
            max_iterations=card.max_iterations,
            tags=tuple(card.tags),
        )
        for card in payload.cards
    ]
    try:
        result = await create_flashcard_batch(
            db, current_user.id, idempotency_key=idempotency_key, cards=cards
        )
    except (IdempotencyKeyReusedError, ImportInProgressError) as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result.is_replay:
        response.status_code = status.HTTP_200_OK
    return FlashcardBatchResponse(
        items=[FlashcardRead.model_validate(c) for c in result.items],
        is_replay=result.is_replay,
    )


@router.get("", response_model=FlashcardListResponse)
async def list_flashcards_endpoint(
    db: DbDep,
    current_user: UserDep,
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    archived: Annotated[ArchiveFilter, Query()] = "active",
    tag: Annotated[str | None, Query(max_length=64)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> FlashcardListResponse:
    try:
        page = await list_flashcards(
            db,
            current_user.id,
            archived=archived,
            cursor=cursor,
            limit=limit,
            tag=tag or None,
            query=q.strip() if q and q.strip() else None,
        )
    except CursorDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return FlashcardListResponse(
        items=[FlashcardRead.model_validate(c) for c in page.items],
        next_cursor=page.next_cursor,
        total=page.total,
    )


@router.post("/generate-answer", response_model=GenerateAnswerResponse)
async def generate_answer_endpoint(
    payload: GenerateAnswerRequest,
    db: DbDep,
    current_user: UserDep,
    settings: SettingsDep,
) -> GenerateAnswerResponse:
    """Produce an AI-generated back face for a given front.

    Uses the provider/key resolution from ``user_settings``. Errors
    from the AI layer become 400s with the message — the create form
    surfaces them inline so the user can either fix Settings or fall
    back to typing their own answer.
    """
    user_row = await get_or_none(db, current_user.id)
    config = resolve_ai_config(settings, user_row)
    try:
        back = await generate_answer(config, payload.front)
    except AnswerGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GenerateAnswerResponse(back=back)


# NOTE: literal-path routes (/due, /stats, /tags, /generate-answer) must all
# precede ``/{card_id}`` so FastAPI matches them before treating the
# segment as a UUID. Keep these routes in this order.
@router.get("/stats", response_model=FlashcardStatsResponse)
async def get_stats_endpoint(
    db: DbDep,
    current_user: UserDep,
    days: Annotated[int, Query(ge=7, le=30)] = 7,
) -> FlashcardStatsResponse:
    return await get_stats(db, current_user.id, window_days=days)


@router.get("/tags", response_model=FlashcardTagsResponse)
async def list_tags_endpoint(db: DbDep, current_user: TagReaderDep) -> FlashcardTagsResponse:
    return FlashcardTagsResponse(tags=await list_tags(db, current_user.id))


@router.get("/due", response_model=FlashcardDueResponse)
async def list_due_endpoint(
    db: DbDep,
    current_user: UserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> FlashcardDueResponse:
    items, total = await list_due_flashcards(db, current_user.id, limit=limit)
    return FlashcardDueResponse(
        items=[FlashcardRead.model_validate(c) for c in items],
        total=total,
    )


@router.get("/{card_id}", response_model=FlashcardRead)
async def get_flashcard_endpoint(
    card_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> FlashcardRead:
    card = await get_flashcard(db, current_user.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    return FlashcardRead.model_validate(card)


@router.patch("/{card_id}", response_model=FlashcardRead)
async def update_flashcard_endpoint(
    card_id: uuid.UUID,
    payload: FlashcardUpdate,
    db: DbDep,
    current_user: UserDep,
) -> FlashcardRead:
    card = await get_flashcard(db, current_user.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")

    data = payload.model_dump(exclude_unset=True)
    card = await update_flashcard(
        db,
        card,
        front=data.get("front"),
        back=data.get("back"),
        max_iterations=data.get("max_iterations"),
        tags=data.get("tags"),
    )
    return FlashcardRead.model_validate(card)


@router.post("/{card_id}/review", response_model=FlashcardRead)
async def review_flashcard_endpoint(
    card_id: uuid.UUID,
    payload: FlashcardReviewRequest,
    db: DbDep,
    current_user: UserDep,
) -> FlashcardRead:
    card = await get_flashcard(db, current_user.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    try:
        card = await review_flashcard(db, card, payload.outcome)
    except InvalidReviewError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return FlashcardRead.model_validate(card)


@router.put("/{card_id}/archive", response_model=FlashcardRead)
async def archive_flashcard_endpoint(
    card_id: uuid.UUID,
    payload: FlashcardArchiveUpdate,
    db: DbDep,
    current_user: UserDep,
) -> FlashcardRead:
    card = await get_flashcard(db, current_user.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    card = await set_archived(db, card, payload.archived)
    return FlashcardRead.model_validate(card)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_flashcard_endpoint(
    card_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> Response:
    card = await get_flashcard(db, current_user.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    await delete_flashcard(db, card)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
