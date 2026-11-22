"""How much fits in a sprint: velocity from history, fallback, adjustment."""

from datetime import UTC, datetime, timedelta

import pytest

from productivity_system.sprints.forecast import (
    ClosedSprintFacts,
    get_forecast,
    get_weekly_rates,
    get_weeks,
)

MONDAY = datetime(2026, 9, 7, tzinfo=UTC)


def sprint(index: int, done_hours: float, weeks: int = 1) -> ClosedSprintFacts:
    start = MONDAY + timedelta(weeks=index)
    return ClosedSprintFacts(
        start_at=start, end_at=start + timedelta(weeks=weeks), done_minutes=int(done_hours * 60)
    )


def test_velocity_is_median_of_last_three_closed_sprints() -> None:
    closed = [sprint(0, 40), sprint(1, 12), sprint(2, 15), sprint(3, 14)]

    forecast = get_forecast(
        closed, sprint_weeks=1, weekly_capacity_hours=16, adjustment_minutes=None
    )

    assert forecast.basis == "history"
    assert forecast.closed_sprint_count == 3
    # The 40 h outlier is older than the last three and drops out.
    assert forecast.velocity_hours == 14
    assert (forecast.low_hours, forecast.high_hours) == (12, 15)
    assert forecast.forecast_hours == 14


def test_sprint_lengths_are_normalised_to_weeks() -> None:
    # 30 h over two weeks is 15 h a week, the same pace as the others.
    closed = [sprint(0, 15), sprint(1, 30, weeks=2), sprint(3, 15)]

    assert get_weekly_rates(closed) == [15, 15, 15]
    forecast = get_forecast(
        closed, sprint_weeks=2, weekly_capacity_hours=None, adjustment_minutes=None
    )
    assert forecast.velocity_hours == 30


def test_too_little_history_falls_back_to_weekly_capacity() -> None:
    forecast = get_forecast(
        [sprint(0, 9), sprint(1, 11)],
        sprint_weeks=2,
        weekly_capacity_hours=16,
        adjustment_minutes=None,
    )

    assert forecast.basis == "capacity"
    assert forecast.closed_sprint_count == 2
    assert forecast.velocity_hours == 32
    assert forecast.forecast_hours == 32


def test_no_history_and_no_capacity_has_no_forecast() -> None:
    forecast = get_forecast([], sprint_weeks=1, weekly_capacity_hours=None, adjustment_minutes=90)

    assert forecast.basis == "none"
    assert forecast.velocity_hours is None
    assert forecast.forecast_hours is None
    assert forecast.adjustment_hours == 1.5


@pytest.mark.parametrize(("minutes", "expected"), [(-90, 13.5), (120, 17.0), (-6000, 0.0)])
def test_adjustment_is_added_and_never_goes_below_zero(minutes: int, expected: float) -> None:
    closed = [sprint(0, 15), sprint(1, 15), sprint(2, 15)]

    forecast = get_forecast(
        closed, sprint_weeks=1, weekly_capacity_hours=None, adjustment_minutes=minutes
    )

    assert forecast.velocity_hours == 15
    assert forecast.forecast_hours == expected


def test_weeks_of_a_sprint() -> None:
    assert get_weeks(MONDAY, MONDAY + timedelta(days=14)) == 2
