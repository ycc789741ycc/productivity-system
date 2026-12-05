"""Scoring and status rules for learning maps (ADR 0009). Pure: no database.

- A choice question is worth one point, earned when the chosen option is the
  correct one. An open question is worth one point per rubric item, and its
  score is the number of items ticked, never a number entered on its own.
- An attempt passes at 70% of its maximum points.
- When even full marks on every open answer cannot reach 70% at submission,
  the attempt fails at once and nothing is queued for evaluation. Once
  answers are queued, the attempt waits until every one is scored, so a low
  first score never drops the others from the queue unscored.
- A skill's status comes from its latest attempt: Passed means Completed and
  awaiting evaluation means Awaiting. Otherwise it is Available when every
  prerequisite is Completed, else Locked. A goal in Draft (none since ADR
  0013) has every skill Locked.
"""

from __future__ import annotations

import enum
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

PASS_NUMERATOR = 7
PASS_DENOMINATOR = 10


class SkillStatus(enum.StrEnum):
    LOCKED = "Locked"
    AVAILABLE = "Available"
    AWAITING = "Awaiting evaluation"
    COMPLETED = "Completed"


class AttemptStatus(enum.StrEnum):
    AWAITING = "Awaiting evaluation"
    PASSED = "Passed"
    FAILED = "Failed"


class CyclicMapError(ValueError):
    """Prerequisites loop back on themselves."""


@dataclass(frozen=True)
class AnswerScore:
    """One answer's points so far; ``points`` is None while unevaluated."""

    points: int | None
    max_points: int


def is_passing(points: int, max_points: int) -> bool:
    # Integer arithmetic so 70% of 6 (4.2) needs 5, never a rounding surprise.
    return points * PASS_DENOMINATOR >= max_points * PASS_NUMERATOR


def get_tick_points(ticks: Sequence[bool]) -> int:
    return sum(1 for tick in ticks if tick)


def get_attempt_status(
    scores: Iterable[AnswerScore], *, can_fail_early: bool = True
) -> tuple[AttemptStatus, int, int]:
    """The attempt's status, earned points and maximum points.

    ``can_fail_early`` is for submission only: an attempt whose answers are
    already queued must not resolve while any of them is unscored.
    """
    scores = list(scores)
    max_points = sum(s.max_points for s in scores)
    earned = sum(s.points or 0 for s in scores)
    pending = sum(s.max_points for s in scores if s.points is None)
    if pending == 0:
        status = AttemptStatus.PASSED if is_passing(earned, max_points) else AttemptStatus.FAILED
        return status, earned, max_points
    if can_fail_early and not is_passing(earned + pending, max_points):
        return AttemptStatus.FAILED, earned, max_points
    return AttemptStatus.AWAITING, earned, max_points


def get_skill_statuses(
    prerequisites: Mapping[uuid.UUID, Sequence[uuid.UUID]],
    latest_attempts: Mapping[uuid.UUID, AttemptStatus],
    *,
    is_goal_active: bool,
) -> dict[uuid.UUID, SkillStatus]:
    """Every skill's status. ``prerequisites`` maps each skill to its own."""
    statuses: dict[uuid.UUID, SkillStatus] = {}
    for skill_id in prerequisites:
        latest = latest_attempts.get(skill_id)
        if latest is AttemptStatus.PASSED:
            statuses[skill_id] = SkillStatus.COMPLETED
        elif latest is AttemptStatus.AWAITING:
            statuses[skill_id] = SkillStatus.AWAITING
    for skill_id, required in prerequisites.items():
        if skill_id in statuses:
            continue
        is_unlocked = is_goal_active and all(
            statuses.get(r) is SkillStatus.COMPLETED for r in required
        )
        statuses[skill_id] = SkillStatus.AVAILABLE if is_unlocked else SkillStatus.LOCKED
    return statuses


def get_topological_order[K](prerequisites: Mapping[K, Sequence[K]]) -> list[K]:
    """Skills ordered so each comes after its prerequisites.

    Raises CyclicMapError when prerequisites form a loop, and KeyError for a
    prerequisite that is not itself a skill.
    """
    order: list[K] = []
    state: dict[K, int] = {}  # 1 = visiting, 2 = done

    def visit(key: K) -> None:
        if state.get(key) == 2:
            return
        if state.get(key) == 1:
            raise CyclicMapError("skill prerequisites form a cycle")
        state[key] = 1
        for required in prerequisites[key]:
            visit(required)
        state[key] = 2
        order.append(key)

    for key in prerequisites:
        visit(key)
    return order
