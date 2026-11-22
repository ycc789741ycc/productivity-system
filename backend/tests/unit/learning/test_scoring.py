"""Scoring and skill-status rules (ADR 0009)."""

import uuid

import pytest

from productivity_system.learning.scoring import (
    AnswerScore,
    AttemptStatus,
    CyclicMapError,
    SkillStatus,
    get_attempt_status,
    get_skill_statuses,
    get_tick_points,
    get_topological_order,
    is_passing,
)


@pytest.mark.parametrize(
    ("points", "max_points", "expected"),
    [(5, 6, True), (4, 6, False), (7, 10, True), (6, 10, False), (1, 1, True), (0, 1, False)],
)
def test_passes_at_seventy_percent(points: int, max_points: int, expected: bool) -> None:
    assert is_passing(points, max_points) is expected


def test_tick_points_count_ticked_items() -> None:
    assert get_tick_points([True, False, True, True]) == 3
    assert get_tick_points([False, False]) == 0


def test_attempt_with_no_open_answers_resolves_at_once() -> None:
    passed = get_attempt_status([AnswerScore(1, 1), AnswerScore(1, 1), AnswerScore(1, 1)])
    assert passed == (AttemptStatus.PASSED, 3, 3)
    failed = get_attempt_status([AnswerScore(1, 1), AnswerScore(0, 1), AnswerScore(0, 1)])
    assert failed == (AttemptStatus.FAILED, 1, 3)


def test_attempt_waits_while_an_open_answer_could_still_pass_it() -> None:
    status = get_attempt_status([AnswerScore(1, 1), AnswerScore(0, 1), AnswerScore(None, 4)])
    assert status == (AttemptStatus.AWAITING, 1, 6)


def test_attempt_fails_early_when_full_marks_cannot_reach_seventy_percent() -> None:
    # 0 of 2 auto points plus at most 4 open points is 4 of 6: below 70%.
    status = get_attempt_status([AnswerScore(0, 1), AnswerScore(0, 1), AnswerScore(None, 4)])
    assert status == (AttemptStatus.FAILED, 0, 6)


def test_attempt_under_evaluation_waits_for_every_open_answer() -> None:
    # Once answers are queued, a low first score must not fail the attempt
    # and drop the other answers from the queue unscored.
    scores = [AnswerScore(0, 4), AnswerScore(None, 4), AnswerScore(None, 4)]
    status = get_attempt_status(scores, can_fail_early=False)
    assert status == (AttemptStatus.AWAITING, 0, 12)


def test_attempt_resolves_once_every_open_answer_is_scored() -> None:
    assert get_attempt_status([AnswerScore(2, 2), AnswerScore(3, 4)])[0] is AttemptStatus.PASSED
    assert get_attempt_status([AnswerScore(2, 2), AnswerScore(1, 4)])[0] is AttemptStatus.FAILED


def _ids(*names: str) -> dict[str, uuid.UUID]:
    return {n: uuid.uuid4() for n in names}


def test_skill_statuses_follow_prerequisites_and_latest_attempts() -> None:
    ids = _ids("programming", "backend", "databases", "distributed", "ai")
    prereqs = {
        ids["programming"]: [],
        ids["backend"]: [ids["programming"]],
        ids["databases"]: [ids["programming"]],
        ids["distributed"]: [ids["backend"], ids["databases"]],
        ids["ai"]: [ids["databases"]],
    }
    latest = {ids["programming"]: AttemptStatus.PASSED, ids["databases"]: AttemptStatus.AWAITING}

    statuses = get_skill_statuses(prereqs, latest, is_goal_active=True)

    assert statuses[ids["programming"]] is SkillStatus.COMPLETED
    assert statuses[ids["backend"]] is SkillStatus.AVAILABLE
    assert statuses[ids["databases"]] is SkillStatus.AWAITING
    # Awaiting evaluation doesn't unlock dependents.
    assert statuses[ids["ai"]] is SkillStatus.LOCKED
    assert statuses[ids["distributed"]] is SkillStatus.LOCKED


def test_failed_latest_attempt_leaves_skill_available() -> None:
    ids = _ids("a")
    statuses = get_skill_statuses(
        {ids["a"]: []}, {ids["a"]: AttemptStatus.FAILED}, is_goal_active=True
    )
    assert statuses[ids["a"]] is SkillStatus.AVAILABLE


def test_draft_goal_locks_every_skill() -> None:
    ids = _ids("a", "b")
    statuses = get_skill_statuses({ids["a"]: [], ids["b"]: [ids["a"]]}, {}, is_goal_active=False)
    assert set(statuses.values()) == {SkillStatus.LOCKED}


def test_topological_order_puts_prerequisites_first() -> None:
    order = get_topological_order({"c": ["a", "b"], "b": ["a"], "a": []})
    assert order.index("a") < order.index("b") < order.index("c")


def test_topological_order_rejects_cycles() -> None:
    with pytest.raises(CyclicMapError):
        get_topological_order({"a": ["c"], "b": ["a"], "c": ["b"]})
