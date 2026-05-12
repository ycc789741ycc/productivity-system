"""Pure scheduling logic for the spaced-repetition flashcard system.

Schedule: a doubling Leitner ladder. Counting only *successful* reviews
(``iteration``), the interval until the next review after the Nth
success is ``2**(N-1)`` days — i.e. 1d, 2d, 4d, 8d, 16d, ... A "forgot"
answer resets ``iteration`` to 0 and schedules a quick re-review in the
same session. When ``iteration`` reaches ``max_iterations`` the card is
archived (``next_review_at`` becomes NULL, ``archived_at`` stamped).

Everything in this module is a pure function with no I/O — the service
layer is responsible for persisting the result.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

DEFAULT_MAX_ITERATIONS = 5
MIN_MAX_ITERATIONS = 1
MAX_MAX_ITERATIONS = 100

# How long to wait before re-showing a card the user just got wrong.
# Short enough to stay in the same review session, long enough to give
# the user a chance to think about something else first.
FORGOT_RESCHEDULE = timedelta(minutes=10)


class ReviewOutcome(enum.StrEnum):
    GOT_IT = "got_it"
    FORGOT = "forgot"


class InvalidReviewError(ValueError):
    """Raised when the caller attempts to review a card that cannot be
    reviewed in its current state (e.g. already archived)."""


@dataclass(frozen=True)
class ReviewResult:
    new_iteration: int
    # NULL when the card has just been archived; the service must clear
    # next_review_at on the row.
    next_review_at: datetime | None
    # NULL unless this review pushed the card into the archived state.
    archived_at: datetime | None
    reviewed_at: datetime


def interval_after_success(new_iteration: int) -> timedelta:
    """Time until the next review after the Nth successful answer.

    ``new_iteration`` is the count of consecutive successful reviews so
    far, post-increment. The first success yields a 1-day interval; each
    subsequent success doubles it.
    """
    if new_iteration < 1:
        # Defensive — callers only invoke this on the success path where
        # the new iteration is at least 1.
        raise ValueError("interval_after_success requires new_iteration >= 1")
    return timedelta(days=2 ** (new_iteration - 1))


def initial_next_review_at(now: datetime) -> datetime:
    """When a freshly created card should first appear in the due queue.

    Cards are due immediately on creation so the user can start the
    spaced-repetition loop on the same day they capture the material.
    """
    return now


def apply_review(
    *,
    current_iteration: int,
    max_iterations: int,
    outcome: ReviewOutcome,
    is_archived: bool,
    now: datetime | None = None,
) -> ReviewResult:
    """Compute the new schedule for a card after a review answer.

    Cap semantics: ``max_iterations`` is the count of successful reviews
    that retires the card. With ``max_iterations=5`` the user sees four
    spaced-out reviews (intervals of 1, 2, 4, 8 days after iterations
    1–4) and the fifth successful answer archives the card without
    scheduling a sixth review. ``max_iterations=1`` archives on the very
    first ``GOT_IT``.
    """
    if is_archived:
        raise InvalidReviewError("Cannot review an archived card")
    moment = now if now is not None else datetime.now(UTC)

    if outcome is ReviewOutcome.FORGOT:
        return ReviewResult(
            new_iteration=0,
            next_review_at=moment + FORGOT_RESCHEDULE,
            archived_at=None,
            reviewed_at=moment,
        )

    new_iteration = current_iteration + 1
    if new_iteration >= max_iterations:
        return ReviewResult(
            new_iteration=new_iteration,
            next_review_at=None,
            archived_at=moment,
            reviewed_at=moment,
        )
    return ReviewResult(
        new_iteration=new_iteration,
        next_review_at=moment + interval_after_success(new_iteration),
        archived_at=None,
        reviewed_at=moment,
    )
