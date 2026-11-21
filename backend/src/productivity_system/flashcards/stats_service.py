"""Analytics queries for the flashcard review-statistics dashboard."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.flashcards.schemas import (
    DailyStats,
    DailyTagStats,
    FlashcardStatsResponse,
    OverallStats,
    TagStats,
)

_STATS_SQL = text(
    """
    WITH reviews_in_window AS (
        SELECT
            r.flashcard_id,
            r.outcome,
            DATE_TRUNC('day', r.reviewed_at AT TIME ZONE 'UTC')::date AS review_day
        FROM flashcard_reviews r
        WHERE r.owner_id = :owner_id
          AND r.reviewed_at >= NOW() AT TIME ZONE 'UTC' - (:days * INTERVAL '1 day')
    ),
    tag_expanded AS (
        SELECT
            f.id AS flashcard_id,
            UNNEST(
                CASE WHEN COALESCE(ARRAY_LENGTH(f.tags, 1), 0) = 0
                     THEN ARRAY['__untagged__']
                     ELSE f.tags
                END
            ) AS tag
        FROM flashcards f
        WHERE f.owner_id = :owner_id
    ),
    joined AS (
        SELECT
            te.tag,
            r.flashcard_id,
            r.outcome,
            r.review_day
        FROM reviews_in_window r
        JOIN tag_expanded te ON te.flashcard_id = r.flashcard_id
    )
    SELECT
        tag,
        review_day,
        COUNT(*)                                        AS total_reviews,
        COUNT(*) FILTER (WHERE outcome = 'got_it')     AS got_it_count,
        COUNT(*) FILTER (WHERE outcome = 'forgot')     AS forgot_count,
        COUNT(DISTINCT flashcard_id)                   AS unique_cards
    FROM joined
    GROUP BY tag, review_day
    ORDER BY tag, review_day
    """
)

# Same window as _STATS_SQL, but each review counted once: per-tag rows
# count a multi-tag card's review under every tag it carries.
_OVERALL_SQL = text(
    """
    SELECT
        DATE_TRUNC('day', r.reviewed_at AT TIME ZONE 'UTC')::date AS review_day,
        COUNT(*)                                     AS total_reviews,
        COUNT(*) FILTER (WHERE r.outcome = 'got_it') AS got_it_count,
        COUNT(*) FILTER (WHERE r.outcome = 'forgot') AS forgot_count
    FROM flashcard_reviews r
    WHERE r.owner_id = :owner_id
      AND r.reviewed_at >= NOW() AT TIME ZONE 'UTC' - (:days * INTERVAL '1 day')
    GROUP BY review_day
    ORDER BY review_day
    """
)

# A card completes when a review pushes iteration to max_iterations, which
# stamps archived_at; a manual archive leaves iteration below the cap.
_COMPLETED_SQL = text(
    """
    SELECT COUNT(*) FROM flashcards f
    WHERE f.owner_id = :owner_id
      AND f.archived_at IS NOT NULL
      AND f.iteration >= f.max_iterations
      AND f.archived_at >= NOW() AT TIME ZONE 'UTC' - (:days * INTERVAL '1 day')
    """
)

WINDOW_DAYS = 7


async def get_stats(
    db: AsyncSession, owner_id: uuid.UUID, *, window_days: int = WINDOW_DAYS
) -> FlashcardStatsResponse:
    rows = (
        (await db.execute(_STATS_SQL, {"owner_id": owner_id, "days": window_days})).mappings().all()
    )

    # Group rows by tag.
    tag_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        tag_rows[row["tag"]].append(dict(row))

    today: date = datetime.now(UTC).date()
    tags_result: list[TagStats] = []

    for tag in sorted(tag_rows):
        day_rows = tag_rows[tag]
        day_set: set[date] = set()
        total_reviews = 0
        got_it_count = 0
        daily: list[DailyTagStats] = []

        for day_row in day_rows:
            review_day = day_row["review_day"]
            day_set.add(review_day)
            total_reviews += day_row["total_reviews"]
            got_it_count += day_row["got_it_count"]
            daily.append(
                DailyTagStats(
                    date=review_day.isoformat(),
                    total_reviews=day_row["total_reviews"],
                    got_it_count=day_row["got_it_count"],
                    forgot_count=day_row["forgot_count"],
                    unique_cards=day_row["unique_cards"],
                )
            )

        streak = _compute_streak(day_set, today, window_days)
        tags_result.append(
            TagStats(
                tag=tag,
                days=daily,
                total_reviews=total_reviews,
                got_it_count=got_it_count,
                streak=streak,
            )
        )

    overall = await _get_overall(db, owner_id, window_days=window_days, today=today)
    return FlashcardStatsResponse(tags=tags_result, overall=overall, window_days=window_days)


async def _get_overall(
    db: AsyncSession, owner_id: uuid.UUID, *, window_days: int, today: date
) -> OverallStats:
    params = {"owner_id": owner_id, "days": window_days}
    rows = (await db.execute(_OVERALL_SQL, params)).mappings().all()
    completed = (await db.execute(_COMPLETED_SQL, params)).scalar_one()
    days = [
        DailyStats(
            date=row["review_day"].isoformat(),
            total_reviews=row["total_reviews"],
            got_it_count=row["got_it_count"],
            forgot_count=row["forgot_count"],
        )
        for row in rows
    ]
    return OverallStats(
        days=days,
        total_reviews=sum(d.total_reviews for d in days),
        got_it_count=sum(d.got_it_count for d in days),
        forgot_count=sum(d.forgot_count for d in days),
        streak=_compute_streak({row["review_day"] for row in rows}, today, window_days),
        completed_count=completed,
    )


def _compute_streak(day_set: set[date], today: date, window_days: int) -> int:
    streak = 0
    for i in range(window_days):
        if (today - timedelta(days=i)) in day_set:
            streak += 1
        else:
            break
    return streak
