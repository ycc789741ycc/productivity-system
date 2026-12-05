"""Request and response bodies for learning goals, skill tests and evaluations."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from productivity_system.knowledge.schemas import CitationRead, SkillMaterialInput
from productivity_system.learning.models import GoalStatus, Grader, QuestionKind
from productivity_system.learning.scoring import (
    AttemptStatus,
    CyclicMapError,
    SkillStatus,
    get_topological_order,
)

MAX_SKILLS = 50
MAX_PREREQUISITES = 10
MAX_QUESTIONS = 10
MIN_OPTIONS = 2
MAX_OPTIONS = 6
MAX_RUBRIC_ITEMS = 6
MAX_SKILL_MATERIALS = 10

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
SkillKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class CitationInput(BaseModel):
    """What a question draws on: one of its skill's materials, by its place
    in the skill's reading list (0 = first), and optionally a section of it,
    by slug or heading words (ADR 0012)."""

    model_config = ConfigDict(extra="forbid")
    material: int = Field(ge=0, lt=MAX_SKILL_MATERIALS)
    section: str | None = Field(default=None, min_length=1, max_length=200)


class QuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: QuestionKind
    prompt: str = Field(min_length=1, max_length=2000)
    options: list[ShortText] | None = Field(
        default=None, min_length=MIN_OPTIONS, max_length=MAX_OPTIONS
    )
    correct_option_index: int | None = Field(default=None, ge=0)
    rubric: list[ShortText] | None = Field(default=None, min_length=1, max_length=MAX_RUBRIC_ITEMS)
    citation: CitationInput | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> QuestionInput:
        if self.kind is QuestionKind.CHOICE:
            if self.options is None or self.correct_option_index is None:
                raise ValueError("a Choice question needs options and correct_option_index")
            if self.correct_option_index >= len(self.options):
                raise ValueError("correct_option_index must point at one of the options")
            if self.rubric is not None:
                raise ValueError("a Choice question has no rubric")
        else:
            if self.rubric is None:
                raise ValueError("an Open question needs a rubric (one point per item)")
            if self.options is not None or self.correct_option_index is not None:
                raise ValueError("an Open question has no options")
        return self


class SkillInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The caller's name for the skill within this map; prerequisites refer to it.
    key: SkillKey
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    requires: list[SkillKey] = Field(default_factory=list, max_length=MAX_PREREQUISITES)
    questions: list[QuestionInput] = Field(min_length=1, max_length=MAX_QUESTIONS)
    # What to read before the test, in order: every skill in a map comes with
    # at least one material, so its test has something to study (ADR 0012).
    materials: list[SkillMaterialInput] = Field(min_length=1, max_length=MAX_SKILL_MATERIALS)

    @model_validator(mode="after")
    def _check_citations(self) -> SkillInput:
        for number, question in enumerate(self.questions, start=1):
            if question.citation and question.citation.material >= len(self.materials):
                raise ValueError(
                    f"skill {self.key!r} question {number} cites material "
                    f"{question.citation.material}, but the skill has "
                    f"{len(self.materials)} materials (counted from 0)"
                )
        return self


def _check_map(skills: list[SkillInput]) -> list[SkillInput]:
    keys = [s.key for s in skills]
    if len(set(keys)) != len(keys):
        raise ValueError("skill keys must be unique")
    known = set(keys)
    for skill in skills:
        if skill.key in skill.requires:
            raise ValueError(f"skill {skill.key!r} cannot require itself")
        unknown = [r for r in skill.requires if r not in known]
        if unknown:
            raise ValueError(f"skill {skill.key!r} requires unknown skills: {', '.join(unknown)}")
    try:
        get_topological_order({s.key: s.requires for s in skills})
    except CyclicMapError as exc:
        raise ValueError(str(exc)) from exc
    return skills


class MapReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skills: list[SkillInput] = Field(min_length=1, max_length=MAX_SKILLS)

    @model_validator(mode="after")
    def _check(self) -> MapReplace:
        _check_map(self.skills)
        return self


class GoalCreate(MapReplace):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class QuestionsReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[QuestionInput] = Field(min_length=1, max_length=MAX_QUESTIONS)


class AnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: uuid.UUID
    chosen_option_index: int | None = Field(default=None, ge=0)
    text: str | None = Field(default=None, max_length=10_000)


class AttemptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grader: Grader
    answers: list[AnswerInput] = Field(min_length=1, max_length=MAX_QUESTIONS)


RubricTicks = Annotated[list[bool], Field(min_length=1, max_length=MAX_RUBRIC_ITEMS)]


class ChatGPTEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric_ticks: RubricTicks
    feedback: str = Field(min_length=1, max_length=2000)


class SelfEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric_ticks: RubricTicks


class EvaluationOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric_ticks: RubricTicks
    reason: str = Field(min_length=1, max_length=1000)


class AttemptSummary(BaseModel):
    id: uuid.UUID
    status: AttemptStatus
    grader: Grader
    points: int
    max_points: int
    created_at: datetime
    resolved_at: datetime | None


class SkillRead(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    position: int
    prerequisite_ids: list[uuid.UUID]
    status: SkillStatus
    choice_question_count: int
    open_question_count: int
    max_points: int
    attempt_count: int
    latest_attempt: AttemptSummary | None
    best_points: int | None
    first_passed_at: datetime | None


class GoalSummary(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    status: GoalStatus
    created_at: datetime
    accepted_at: datetime | None
    skill_count: int
    completed_count: int
    awaiting_count: int
    available_count: int


class GoalRead(GoalSummary):
    skills: list[SkillRead]


class GoalListResponse(BaseModel):
    items: list[GoalSummary]


class QuestionRead(BaseModel):
    """A question as the person taking the test sees it: no correct option."""

    id: uuid.UUID
    kind: QuestionKind
    prompt: str
    options: list[str] | None
    rubric: list[str] | None
    citation: CitationRead | None


class SkillTestRead(BaseModel):
    learning_skill_id: uuid.UUID
    learning_goal_id: uuid.UUID
    title: str
    status: SkillStatus
    max_points: int
    questions: list[QuestionRead]


class AnswerRead(BaseModel):
    id: uuid.UUID
    position: int
    kind: QuestionKind
    prompt: str
    options: list[str] | None
    correct_option_index: int | None
    chosen_option_index: int | None
    text: str | None
    rubric: list[str] | None
    citation: CitationRead | None
    rubric_ticks: list[bool] | None
    points: int | None
    max_points: int
    evaluated_by: Grader | None
    evaluated_at: datetime | None
    chatgpt_ticks: list[bool] | None
    feedback: str | None
    override_reason: str | None
    confirmed_at: datetime | None


class AttemptRead(AttemptSummary):
    learning_skill_id: uuid.UUID
    skill_title: str
    answers: list[AnswerRead]


class AttemptListResponse(BaseModel):
    items: list[AttemptRead]


EvaluationState = Literal["pending", "scored_by_chatgpt"]


class EvaluationItem(BaseModel):
    """An open answer waiting for a score, or scored by ChatGPT and not yet
    confirmed or overridden by the user."""

    state: EvaluationState
    answer: AnswerRead
    skill_attempt_id: uuid.UUID
    grader: Grader
    learning_skill_id: uuid.UUID
    skill_title: str
    learning_goal_id: uuid.UUID
    goal_title: str
    submitted_at: datetime


class EvaluationListResponse(BaseModel):
    items: list[EvaluationItem]
