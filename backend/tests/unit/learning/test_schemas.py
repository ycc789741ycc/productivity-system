"""Validation of learning maps and skill questions (ADR 0009)."""

from typing import Any

import pytest
from pydantic import ValidationError

from productivity_system.learning.schemas import GoalCreate, QuestionInput

CHOICE: dict[str, Any] = {
    "kind": "Choice",
    "prompt": "Which status code means not found?",
    "options": ["401", "404", "500"],
    "correct_option_index": 1,
}
OPEN: dict[str, Any] = {
    "kind": "Open",
    "prompt": "Design the ticket endpoints.",
    "rubric": ["Resources", "Auth", "Ownership", "Errors"],
}


def _skill(key: str, requires: list[str] | None = None) -> dict[str, Any]:
    return {
        "key": key,
        "title": key.title(),
        "requires": requires or [],
        "questions": [CHOICE],
        "materials": [{"title": "Notes"}],
    }


def test_valid_map() -> None:
    goal = GoalCreate.model_validate(
        {
            "title": "Software engineering",
            "skills": [_skill("programming"), _skill("backend", ["programming"])],
        }
    )
    assert [s.key for s in goal.skills] == ["programming", "backend"]


@pytest.mark.parametrize(
    ("skills", "message"),
    [
        ([_skill("a"), _skill("a")], "unique"),
        ([_skill("a", ["missing"])], "unknown"),
        ([_skill("a", ["a"])], "itself"),
        ([_skill("a", ["b"]), _skill("b", ["a"])], "cycle"),
    ],
)
def test_rejects_broken_maps(skills: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        GoalCreate.model_validate({"title": "Goal", "skills": skills})


def test_a_skill_needs_a_question() -> None:
    with pytest.raises(ValidationError):
        GoalCreate.model_validate(
            {"title": "Goal", "skills": [{"key": "a", "title": "A", "questions": []}]}
        )


def test_question_kinds() -> None:
    assert QuestionInput.model_validate(CHOICE).correct_option_index == 1
    assert QuestionInput.model_validate(OPEN).rubric == ["Resources", "Auth", "Ownership", "Errors"]


@pytest.mark.parametrize(
    "body",
    [
        {**CHOICE, "correct_option_index": 3},
        {**CHOICE, "options": ["only one"]},
        {**CHOICE, "rubric": ["x"]},
        {"kind": "Choice", "prompt": "No options"},
        {"kind": "Open", "prompt": "No rubric"},
        {**OPEN, "options": ["a", "b"]},
        {**OPEN, "rubric": [f"item {i}" for i in range(7)]},
    ],
)
def test_rejects_malformed_questions(body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        QuestionInput.model_validate(body)
