"""How many estimated hours fit in a sprint, from sprint history (ADR 0008).

Pure functions over plain facts, so every rule is unit-tested without a
database:

- Velocity is the median of the Done hours of the last VELOCITY_SPRINTS
  closed sprints, each first turned into hours per week so a change of
  sprint length doesn't skew it, then scaled to the sprint being planned.
- The likely range is the lowest and highest of those same sprints.
- With fewer closed sprints than that, the forecast falls back to the
  user's weekly capacity setting times the sprint's length in weeks.
- A capacity adjustment (only ever one the user accepted) is added on top.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

# Closed sprints the velocity median uses.
VELOCITY_SPRINTS = 3
# Sprints the history chart shows.
HISTORY_SPRINTS = 8

ForecastBasis = Literal["history", "capacity", "none"]


@dataclass(frozen=True)
class ClosedSprintFacts:
    start_at: datetime
    end_at: datetime
    done_minutes: int


@dataclass(frozen=True)
class Forecast:
    sprint_weeks: float
    basis: ForecastBasis
    # Closed sprints the forecast could draw on (at most VELOCITY_SPRINTS).
    closed_sprint_count: int
    velocity_hours: float | None
    low_hours: float | None
    high_hours: float | None
    adjustment_hours: float
    # velocity_hours + adjustment_hours, never below zero; None without a basis.
    forecast_hours: float | None


def get_weeks(start_at: datetime, end_at: datetime) -> float:
    return (end_at - start_at) / timedelta(weeks=1)


def get_weekly_rates(closed: Sequence[ClosedSprintFacts]) -> list[float]:
    """Done hours per week of the last VELOCITY_SPRINTS sprints, oldest first."""
    recent = closed[-VELOCITY_SPRINTS:]
    return [s.done_minutes / 60 / get_weeks(s.start_at, s.end_at) for s in recent]


def get_forecast(
    closed: Sequence[ClosedSprintFacts],
    *,
    sprint_weeks: float,
    weekly_capacity_hours: int | None,
    adjustment_minutes: int | None,
) -> Forecast:
    """``closed`` is the user's closed sprints, oldest first."""
    adjustment_hours = (adjustment_minutes or 0) / 60
    rates = get_weekly_rates(closed)
    if len(rates) >= VELOCITY_SPRINTS:
        basis: ForecastBasis = "history"
        velocity: float | None = statistics.median(rates) * sprint_weeks
        low: float | None = min(rates) * sprint_weeks
        high: float | None = max(rates) * sprint_weeks
    elif weekly_capacity_hours is not None:
        basis = "capacity"
        velocity = low = high = weekly_capacity_hours * sprint_weeks
    else:
        basis = "none"
        velocity = low = high = None
    return Forecast(
        sprint_weeks=sprint_weeks,
        basis=basis,
        closed_sprint_count=len(rates),
        velocity_hours=velocity,
        low_hours=low,
        high_hours=high,
        adjustment_hours=adjustment_hours,
        forecast_hours=max(0.0, velocity + adjustment_hours) if velocity is not None else None,
    )
