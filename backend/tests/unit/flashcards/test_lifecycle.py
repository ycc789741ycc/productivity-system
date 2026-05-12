from datetime import UTC, datetime, timedelta

import pytest

from productivity_system.flashcards.lifecycle import (
    FORGOT_RESCHEDULE,
    InvalidReviewError,
    ReviewOutcome,
    apply_review,
    interval_after_success,
)


@pytest.mark.parametrize(
    ("new_iteration", "expected_days"),
    [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16), (10, 512)],
)
def test_interval_doubles_each_iteration(new_iteration: int, expected_days: int) -> None:
    assert interval_after_success(new_iteration) == timedelta(days=expected_days)


def test_interval_rejects_non_positive_iteration() -> None:
    with pytest.raises(ValueError):
        interval_after_success(0)


def test_got_it_advances_iteration_and_schedules_next_review() -> None:
    moment = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    result = apply_review(
        current_iteration=0,
        max_iterations=5,
        outcome=ReviewOutcome.GOT_IT,
        is_archived=False,
        now=moment,
    )
    assert result.new_iteration == 1
    assert result.next_review_at == moment + timedelta(days=1)
    assert result.archived_at is None
    assert result.reviewed_at == moment


def test_got_it_doubles_subsequent_intervals() -> None:
    moment = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    result = apply_review(
        current_iteration=2,
        max_iterations=5,
        outcome=ReviewOutcome.GOT_IT,
        is_archived=False,
        now=moment,
    )
    assert result.new_iteration == 3
    assert result.next_review_at == moment + timedelta(days=4)


def test_final_got_it_archives_the_card() -> None:
    moment = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    result = apply_review(
        current_iteration=4,
        max_iterations=5,
        outcome=ReviewOutcome.GOT_IT,
        is_archived=False,
        now=moment,
    )
    assert result.new_iteration == 5
    assert result.next_review_at is None
    assert result.archived_at == moment


def test_forgot_resets_iteration_and_schedules_short_retry() -> None:
    moment = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    result = apply_review(
        current_iteration=3,
        max_iterations=5,
        outcome=ReviewOutcome.FORGOT,
        is_archived=False,
        now=moment,
    )
    assert result.new_iteration == 0
    assert result.next_review_at == moment + FORGOT_RESCHEDULE
    assert result.archived_at is None


def test_reviewing_archived_card_raises() -> None:
    with pytest.raises(InvalidReviewError):
        apply_review(
            current_iteration=5,
            max_iterations=5,
            outcome=ReviewOutcome.GOT_IT,
            is_archived=True,
        )


def test_max_iterations_of_one_archives_on_first_success() -> None:
    moment = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    result = apply_review(
        current_iteration=0,
        max_iterations=1,
        outcome=ReviewOutcome.GOT_IT,
        is_archived=False,
        now=moment,
    )
    assert result.new_iteration == 1
    assert result.archived_at == moment
    assert result.next_review_at is None
