"""Persistence + scheduling glue for flashcards.

Owner-scoping is enforced on every read and write (queries always carry
``Flashcard.owner_id == owner_id``); the router converts a ``None``
return into a 404 so the existence of another user's card is not
leaked. The scheduling math lives in ``lifecycle``; this module just
loads, applies the pure result, and persists.
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from productivity_system.flashcards.lifecycle import (
    DEFAULT_MAX_ITERATIONS,
    ReviewOutcome,
    apply_review,
    initial_next_review_at,
)
from productivity_system.flashcards.models import Flashcard, FlashcardImport, FlashcardReview

MAX_LIMIT = 100
DEFAULT_LIMIT = 50

ArchiveFilter = Literal["active", "archived", "all"]


class CursorDecodeError(ValueError):
    pass


class IdempotencyKeyReusedError(Exception):
    """The key was already used for a batch with different contents."""


class ImportInProgressError(Exception):
    """Another request with the same key is creating this batch right now."""


def encode_cursor(created_at: datetime, card_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{card_id}".encode()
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
class FlashcardPage:
    items: list[Flashcard]
    next_cursor: str | None
    total: int


async def create_flashcard(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    front: str,
    back: str,
    max_iterations: int | None = None,
    tags: list[str] | None = None,
) -> Flashcard:
    # Per-card setting: honour an explicit value, otherwise fall back to
    # the system default. There is no per-user default anymore.
    resolved_max = max_iterations if max_iterations is not None else DEFAULT_MAX_ITERATIONS
    now = datetime.now(UTC)
    card = Flashcard(
        owner_id=owner_id,
        front=front,
        back=back,
        tags=tags or [],
        iteration=0,
        max_iterations=resolved_max,
        next_review_at=initial_next_review_at(now),
    )
    db.add(card)
    await db.flush()
    await db.refresh(card)
    return card


@dataclass(frozen=True)
class NewFlashcard:
    front: str
    back: str
    max_iterations: int | None = None
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class FlashcardBatchResult:
    items: list[Flashcard]
    is_replay: bool


def get_batch_hash(cards: list[NewFlashcard]) -> str:
    canonical = json.dumps([asdict(card) for card in cards], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def create_flashcard_batch(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    idempotency_key: str,
    cards: list[NewFlashcard],
) -> FlashcardBatchResult:
    """Create every card, or none: the request's transaction holds them all.

    The first request with a key records the import before creating cards,
    so a concurrent duplicate waits on the unique index and then fails with
    ``ImportInProgressError``; its retry, after this commits, is a replay.
    """
    request_hash = get_batch_hash(cards)

    existing = await _get_import(db, owner_id, idempotency_key)
    if existing is not None:
        return await _get_replay(db, owner_id, existing, request_hash)

    record = FlashcardImport(
        owner_id=owner_id,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        flashcard_ids=[],
    )
    try:
        async with db.begin_nested():
            db.add(record)
            await db.flush()
    except IntegrityError as exc:
        raise ImportInProgressError(
            "A request with this Idempotency-Key is already being processed; retry shortly"
        ) from exc

    created = [
        await create_flashcard(
            db,
            owner_id,
            front=card.front,
            back=card.back,
            max_iterations=card.max_iterations,
            tags=list(card.tags),
        )
        for card in cards
    ]
    record.flashcard_ids = [card.id for card in created]
    await db.flush()
    return FlashcardBatchResult(items=created, is_replay=False)


async def _get_import(
    db: AsyncSession, owner_id: uuid.UUID, idempotency_key: str
) -> FlashcardImport | None:
    stmt = select(FlashcardImport).where(
        FlashcardImport.owner_id == owner_id,
        FlashcardImport.idempotency_key == idempotency_key,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _get_replay(
    db: AsyncSession, owner_id: uuid.UUID, record: FlashcardImport, request_hash: str
) -> FlashcardBatchResult:
    if record.request_hash != request_hash:
        raise IdempotencyKeyReusedError(
            "This Idempotency-Key was already used for a different batch; use a new key"
        )
    if not record.flashcard_ids:
        return FlashcardBatchResult(items=[], is_replay=True)
    stmt = select(Flashcard).where(
        Flashcard.owner_id == owner_id, Flashcard.id.in_(record.flashcard_ids)
    )
    by_id = {card.id: card for card in (await db.execute(stmt)).scalars().all()}
    # In the original order; cards deleted since are left out.
    items = [by_id[card_id] for card_id in record.flashcard_ids if card_id in by_id]
    return FlashcardBatchResult(items=items, is_replay=True)


async def get_flashcard(
    db: AsyncSession, owner_id: uuid.UUID, card_id: uuid.UUID
) -> Flashcard | None:
    stmt = select(Flashcard).where(Flashcard.id == card_id, Flashcard.owner_id == owner_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_flashcards(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    archived: ArchiveFilter = "active",
    cursor: str | None = None,
    limit: int = DEFAULT_LIMIT,
    tag: str | None = None,
    query: str | None = None,
) -> FlashcardPage:
    limit = max(1, min(limit, MAX_LIMIT))

    filters: list[ColumnElement[bool]] = [Flashcard.owner_id == owner_id]
    if archived == "active":
        filters.append(Flashcard.archived_at.is_(None))
    elif archived == "archived":
        filters.append(Flashcard.archived_at.is_not(None))
    if tag:
        filters.append(Flashcard.tags.contains([tag]))
    if query:
        # Front only: searching the back would surface answers outside review.
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        filters.append(Flashcard.front.ilike(f"%{escaped}%", escape="\\"))

    total = (
        await db.execute(select(func.count()).select_from(Flashcard).where(*filters))
    ).scalar_one()
    stmt = select(Flashcard).where(*filters)

    if cursor is not None:
        cursor_ts, cursor_id = decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                Flashcard.created_at < cursor_ts,
                and_(Flashcard.created_at == cursor_ts, Flashcard.id < cursor_id),
            )
        )

    stmt = stmt.order_by(Flashcard.created_at.desc(), Flashcard.id.desc()).limit(limit + 1)
    rows = list((await db.execute(stmt)).scalars().all())

    next_cursor: str | None = None
    if len(rows) > limit:
        rows = rows[:limit]
        last = rows[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    return FlashcardPage(items=rows, next_cursor=next_cursor, total=total)


async def list_due_flashcards(
    db: AsyncSession, owner_id: uuid.UUID, *, limit: int = MAX_LIMIT
) -> tuple[list[Flashcard], int]:
    """Cards whose next_review_at is in the past or now, not archived.

    Returns both the (capped) item list and the full count so the UI can
    show an accurate "X due" badge even when the queue is paginated.
    Ordering puts the most overdue card first so the user always works
    through the worst-overdue items, then ties break by creation order.
    """
    limit = max(1, min(limit, MAX_LIMIT))
    now = datetime.now(UTC)
    base = select(Flashcard).where(
        Flashcard.owner_id == owner_id,
        Flashcard.archived_at.is_(None),
        Flashcard.next_review_at.is_not(None),
        Flashcard.next_review_at <= now,
    )
    rows = list(
        (
            await db.execute(
                base.order_by(Flashcard.next_review_at.asc(), Flashcard.created_at.asc()).limit(
                    limit
                )
            )
        )
        .scalars()
        .all()
    )

    count_stmt = select(func.count()).select_from(base.subquery())
    total = int((await db.execute(count_stmt)).scalar_one())
    return rows, total


async def update_flashcard(
    db: AsyncSession,
    card: Flashcard,
    *,
    front: str | None = None,
    back: str | None = None,
    max_iterations: int | None = None,
    tags: list[str] | None = None,
) -> Flashcard:
    if front is not None:
        card.front = front
    if back is not None:
        card.back = back
    if max_iterations is not None:
        card.max_iterations = max_iterations
        # If the user shrinks the cap below the current iteration, the
        # card has effectively completed its course — archive it. If the
        # cap is raised back above iteration on an archived card, the
        # explicit /archive endpoint is the way to reopen it; we don't
        # auto-reopen here to keep editing safe.
        if card.archived_at is None and card.iteration >= max_iterations:
            now = datetime.now(UTC)
            card.archived_at = now
            card.next_review_at = None
    if tags is not None:
        card.tags = tags

    await db.flush()
    await db.refresh(card)
    return card


async def review_flashcard(db: AsyncSession, card: Flashcard, outcome: ReviewOutcome) -> Flashcard:
    result = apply_review(
        current_iteration=card.iteration,
        max_iterations=card.max_iterations,
        outcome=outcome,
        is_archived=card.archived_at is not None,
    )
    card.iteration = result.new_iteration
    card.next_review_at = result.next_review_at
    card.last_reviewed_at = result.reviewed_at
    if result.archived_at is not None:
        card.archived_at = result.archived_at
    await db.flush()
    await db.refresh(card)

    review_row = FlashcardReview(
        flashcard_id=card.id,
        owner_id=card.owner_id,
        outcome=outcome.value,
        reviewed_at=result.reviewed_at,
    )
    db.add(review_row)
    await db.flush()

    return card


async def set_archived(db: AsyncSession, card: Flashcard, archived: bool) -> Flashcard:
    """Manually archive or unarchive a card.

    Archive: stamp ``archived_at`` and clear ``next_review_at`` so it
    drops out of the due queue. Unarchive: reset progress so the card
    re-enters the rotation from the start — the user has chosen to
    re-learn it.
    """
    now = datetime.now(UTC)
    if archived:
        card.archived_at = now
        card.next_review_at = None
    else:
        card.archived_at = None
        card.iteration = 0
        card.next_review_at = now
    await db.flush()
    await db.refresh(card)
    return card


async def delete_flashcard(db: AsyncSession, card: Flashcard) -> None:
    await db.delete(card)
    await db.flush()


async def list_tags(db: AsyncSession, owner_id: uuid.UUID) -> list[str]:
    stmt = text(
        """
        SELECT DISTINCT UNNEST(tags) AS tag
        FROM flashcards
        WHERE owner_id = :owner_id
          AND array_length(tags, 1) > 0
        ORDER BY tag
        """
    )
    return list((await db.execute(stmt, {"owner_id": owner_id})).scalars().all())
