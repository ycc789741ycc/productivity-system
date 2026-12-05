"""Learning goals, skill tests and their evaluation (ADR 0009).

Rules beyond scoring.py:

- ChatGPT creates a goal with its whole map in one call, Active at once: its
  starting skills are available straight away (ADR 0013; ADR 0009 had a
  Draft the user accepted). The whole map can be replaced until the user
  makes the first attempt on any of its skills, so no attempt is ever lost.
- A test is taken on an Available skill, or retaken on a Completed one,
  never while an attempt awaits evaluation. Every question is answered once.
- An open answer is scored by ticking its rubric, by whoever the attempt
  names as grader. While ChatGPT is the grader the user can't tick it; they
  first switch the attempt to self-review, which takes it out of ChatGPT's
  queue (answers ChatGPT already scored keep their scores). A
  ChatGPT score counts at once; the user then confirms it or overrides it
  with other ticks and a reason, and ChatGPT's own ticks stay on record.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.knowledge.library import (
    KnowledgeNotFoundError,
    create_skill_materials,
    delete_materials_created_for_goal,
    list_skill_materials,
)
from productivity_system.knowledge.models import Material, MaterialOrigin
from productivity_system.knowledge.schemas import CitationRead
from productivity_system.knowledge.sections import CitationError, get_citation
from productivity_system.learning.models import (
    GoalStatus,
    Grader,
    LearningGoal,
    LearningSkill,
    LearningSkillPrerequisite,
    QuestionKind,
    SkillAnswer,
    SkillAttempt,
    SkillQuestion,
)
from productivity_system.learning.schemas import (
    AnswerRead,
    AttemptCreate,
    AttemptRead,
    AttemptSummary,
    EvaluationItem,
    EvaluationState,
    GoalCreate,
    GoalRead,
    GoalSummary,
    MapReplace,
    QuestionInput,
    QuestionRead,
    SkillInput,
    SkillRead,
    SkillTestRead,
)
from productivity_system.learning.scoring import (
    AnswerScore,
    AttemptStatus,
    SkillStatus,
    get_attempt_status,
    get_skill_statuses,
    get_tick_points,
    get_topological_order,
)

MAX_LISTED_EVALUATIONS = 100


class LearningConflictError(ValueError):
    """The request breaks a rule given the goal, skill or attempt's state."""


class InvalidAnswersError(ValueError):
    """Submitted answers don't match the skill's questions."""


class InvalidMapError(ValueError):
    """A map or test names a material that isn't the user's, or cites a
    section its material doesn't have (ADR 0012)."""


@dataclass
class _GoalFacts:
    skills: list[LearningSkill]
    prerequisites: dict[uuid.UUID, list[uuid.UUID]]
    questions: dict[uuid.UUID, list[SkillQuestion]]
    attempts: dict[uuid.UUID, list[SkillAttempt]]  # oldest first
    statuses: dict[uuid.UUID, SkillStatus]


def _now() -> datetime:
    return datetime.now(UTC)


def get_question_points(question: SkillQuestion | SkillAnswer) -> int:
    if question.kind is QuestionKind.CHOICE:
        return 1
    return len(question.rubric or [])


def get_answer_score(answer: SkillAnswer) -> AnswerScore:
    max_points = get_question_points(answer)
    if answer.kind is QuestionKind.CHOICE:
        is_correct = answer.chosen_option_index == answer.correct_option_index
        return AnswerScore(points=1 if is_correct else 0, max_points=max_points)
    if answer.rubric_ticks is None:
        return AnswerScore(points=None, max_points=max_points)
    return AnswerScore(points=get_tick_points(answer.rubric_ticks), max_points=max_points)


# Reads -------------------------------------------------------------------


async def get_goal(
    db: AsyncSession, owner_id: uuid.UUID, goal_id: uuid.UUID
) -> LearningGoal | None:
    stmt = select(LearningGoal).where(LearningGoal.id == goal_id, LearningGoal.owner_id == owner_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_skill(
    db: AsyncSession, owner_id: uuid.UUID, skill_id: uuid.UUID
) -> tuple[LearningSkill, LearningGoal] | None:
    stmt = (
        select(LearningSkill, LearningGoal)
        .join(LearningGoal, LearningGoal.id == LearningSkill.learning_goal_id)
        .where(LearningSkill.id == skill_id, LearningGoal.owner_id == owner_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    return (row[0], row[1]) if row else None


async def _get_goal_facts(
    db: AsyncSession, goals: Sequence[LearningGoal]
) -> dict[uuid.UUID, _GoalFacts]:
    goal_ids = [g.id for g in goals]
    if not goal_ids:
        return {}
    skills = (
        (
            await db.execute(
                select(LearningSkill)
                .where(LearningSkill.learning_goal_id.in_(goal_ids))
                .order_by(LearningSkill.position)
            )
        )
        .scalars()
        .all()
    )
    skill_ids = [s.id for s in skills]
    prerequisites: dict[uuid.UUID, list[uuid.UUID]] = {s.id: [] for s in skills}
    questions: dict[uuid.UUID, list[SkillQuestion]] = defaultdict(list)
    attempts: dict[uuid.UUID, list[SkillAttempt]] = defaultdict(list)
    if skill_ids:
        for link in (
            await db.execute(
                select(LearningSkillPrerequisite).where(
                    LearningSkillPrerequisite.learning_skill_id.in_(skill_ids)
                )
            )
        ).scalars():
            prerequisites[link.learning_skill_id].append(link.prerequisite_learning_skill_id)
        for question in (
            await db.execute(
                select(SkillQuestion)
                .where(SkillQuestion.learning_skill_id.in_(skill_ids))
                .order_by(SkillQuestion.position)
            )
        ).scalars():
            questions[question.learning_skill_id].append(question)
        for attempt in (
            await db.execute(
                select(SkillAttempt)
                .where(SkillAttempt.learning_skill_id.in_(skill_ids))
                .order_by(SkillAttempt.created_at, SkillAttempt.id)
            )
        ).scalars():
            attempts[attempt.learning_skill_id].append(attempt)

    facts: dict[uuid.UUID, _GoalFacts] = {}
    for goal in goals:
        goal_skills = [s for s in skills if s.learning_goal_id == goal.id]
        goal_prereqs = {s.id: prerequisites[s.id] for s in goal_skills}
        latest = {s.id: attempts[s.id][-1].status for s in goal_skills if attempts[s.id]}
        facts[goal.id] = _GoalFacts(
            skills=goal_skills,
            prerequisites=goal_prereqs,
            questions={s.id: questions[s.id] for s in goal_skills},
            attempts={s.id: attempts[s.id] for s in goal_skills},
            statuses=get_skill_statuses(
                goal_prereqs, latest, is_goal_active=goal.status is GoalStatus.ACTIVE
            ),
        )
    return facts


def _get_attempt_summary(attempt: SkillAttempt) -> AttemptSummary:
    return AttemptSummary(
        id=attempt.id,
        status=attempt.status,
        grader=attempt.grader,
        points=attempt.points,
        max_points=attempt.max_points,
        created_at=attempt.created_at,
        resolved_at=attempt.resolved_at,
    )


def _get_goal_summary(goal: LearningGoal, facts: _GoalFacts) -> GoalSummary:
    counts: defaultdict[SkillStatus, int] = defaultdict(int)
    for status in facts.statuses.values():
        counts[status] += 1
    return GoalSummary(
        id=goal.id,
        title=goal.title,
        description=goal.description,
        status=goal.status,
        created_at=goal.created_at,
        accepted_at=goal.accepted_at,
        skill_count=len(facts.skills),
        completed_count=counts[SkillStatus.COMPLETED],
        awaiting_count=counts[SkillStatus.AWAITING],
        available_count=counts[SkillStatus.AVAILABLE],
    )


def _get_skill_read(skill: LearningSkill, facts: _GoalFacts) -> SkillRead:
    questions = facts.questions[skill.id]
    attempts = facts.attempts[skill.id]
    resolved = [a for a in attempts if a.status is not AttemptStatus.AWAITING]
    passed = [a for a in attempts if a.status is AttemptStatus.PASSED]
    return SkillRead(
        id=skill.id,
        title=skill.title,
        description=skill.description,
        position=skill.position,
        prerequisite_ids=facts.prerequisites[skill.id],
        status=facts.statuses[skill.id],
        choice_question_count=sum(1 for q in questions if q.kind is QuestionKind.CHOICE),
        open_question_count=sum(1 for q in questions if q.kind is QuestionKind.OPEN),
        max_points=sum(get_question_points(q) for q in questions),
        attempt_count=len(attempts),
        latest_attempt=_get_attempt_summary(attempts[-1]) if attempts else None,
        best_points=max((a.points for a in resolved), default=None),
        first_passed_at=passed[0].resolved_at if passed else None,
    )


async def list_goal_summaries(db: AsyncSession, owner_id: uuid.UUID) -> list[GoalSummary]:
    goals = (
        (
            await db.execute(
                select(LearningGoal)
                .where(LearningGoal.owner_id == owner_id)
                .order_by(LearningGoal.created_at.desc(), LearningGoal.id.desc())
            )
        )
        .scalars()
        .all()
    )
    facts = await _get_goal_facts(db, goals)
    return [_get_goal_summary(g, facts[g.id]) for g in goals]


async def get_goal_read(db: AsyncSession, goal: LearningGoal) -> GoalRead:
    facts = (await _get_goal_facts(db, [goal]))[goal.id]
    summary = _get_goal_summary(goal, facts)
    return GoalRead(
        **summary.model_dump(), skills=[_get_skill_read(s, facts) for s in facts.skills]
    )


async def get_skill_status(
    db: AsyncSession, skill: LearningSkill, goal: LearningGoal
) -> SkillStatus:
    facts = (await _get_goal_facts(db, [goal]))[goal.id]
    return facts.statuses[skill.id]


async def get_skill_test(
    db: AsyncSession, skill: LearningSkill, goal: LearningGoal
) -> SkillTestRead:
    facts = (await _get_goal_facts(db, [goal]))[goal.id]
    questions = facts.questions[skill.id]
    return SkillTestRead(
        learning_skill_id=skill.id,
        learning_goal_id=goal.id,
        title=skill.title,
        status=facts.statuses[skill.id],
        max_points=sum(get_question_points(q) for q in questions),
        questions=[
            QuestionRead(
                id=q.id,
                kind=q.kind,
                prompt=q.prompt,
                options=q.options,
                rubric=q.rubric,
                citation=_get_citation_read(q.citation),
            )
            for q in questions
        ],
    )


def _get_citation_read(citation: dict[str, Any] | None) -> CitationRead | None:
    return CitationRead.model_validate(citation) if citation else None


def _get_answer_read(answer: SkillAnswer) -> AnswerRead:
    score = get_answer_score(answer)
    return AnswerRead(
        id=answer.id,
        position=answer.position,
        kind=answer.kind,
        prompt=answer.prompt,
        options=answer.options,
        correct_option_index=answer.correct_option_index,
        chosen_option_index=answer.chosen_option_index,
        text=answer.text,
        rubric=answer.rubric,
        citation=_get_citation_read(answer.citation),
        rubric_ticks=answer.rubric_ticks,
        points=score.points,
        max_points=score.max_points,
        evaluated_by=answer.evaluated_by,
        evaluated_at=answer.evaluated_at,
        chatgpt_ticks=answer.chatgpt_ticks,
        feedback=answer.feedback,
        override_reason=answer.override_reason,
        confirmed_at=answer.confirmed_at,
    )


async def _get_answers(
    db: AsyncSession, attempt_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[SkillAnswer]]:
    grouped: dict[uuid.UUID, list[SkillAnswer]] = defaultdict(list)
    if not attempt_ids:
        return grouped
    for answer in (
        await db.execute(
            select(SkillAnswer)
            .where(SkillAnswer.skill_attempt_id.in_(attempt_ids))
            .order_by(SkillAnswer.position)
        )
    ).scalars():
        grouped[answer.skill_attempt_id].append(answer)
    return grouped


def _get_attempt_read(
    attempt: SkillAttempt, skill: LearningSkill, answers: list[SkillAnswer]
) -> AttemptRead:
    return AttemptRead(
        **_get_attempt_summary(attempt).model_dump(),
        learning_skill_id=skill.id,
        skill_title=skill.title,
        answers=[_get_answer_read(a) for a in answers],
    )


async def list_attempts(db: AsyncSession, skill: LearningSkill) -> list[AttemptRead]:
    """Every attempt at ``skill``, newest first."""
    attempts = (
        (
            await db.execute(
                select(SkillAttempt)
                .where(SkillAttempt.learning_skill_id == skill.id)
                .order_by(SkillAttempt.created_at.desc(), SkillAttempt.id.desc())
            )
        )
        .scalars()
        .all()
    )
    answers = await _get_answers(db, [a.id for a in attempts])
    return [_get_attempt_read(a, skill, answers[a.id]) for a in attempts]


async def list_evaluations(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    state: EvaluationState | None = None,
    grader: Grader | None = None,
) -> list[EvaluationItem]:
    """Open answers waiting for a score, and ChatGPT scores awaiting the
    user's confirmation, oldest first."""
    stmt = (
        select(SkillAnswer, SkillAttempt, LearningSkill, LearningGoal)
        .join(SkillAttempt, SkillAttempt.id == SkillAnswer.skill_attempt_id)
        .join(LearningSkill, LearningSkill.id == SkillAttempt.learning_skill_id)
        .join(LearningGoal, LearningGoal.id == LearningSkill.learning_goal_id)
        .where(SkillAttempt.owner_id == owner_id, SkillAnswer.kind == QuestionKind.OPEN)
        .order_by(SkillAttempt.created_at, SkillAnswer.position)
        .limit(MAX_LISTED_EVALUATIONS)
    )
    is_pending = (SkillAnswer.rubric_ticks.is_(None)) & (
        SkillAttempt.status == AttemptStatus.AWAITING
    )
    is_unconfirmed = (SkillAnswer.evaluated_by == Grader.CHATGPT) & (
        SkillAnswer.confirmed_at.is_(None)
    )
    if state == "pending":
        stmt = stmt.where(is_pending)
    elif state == "scored_by_chatgpt":
        stmt = stmt.where(is_unconfirmed)
    else:
        stmt = stmt.where(is_pending | is_unconfirmed)
    if grader is not None:
        stmt = stmt.where(SkillAttempt.grader == grader)
    items: list[EvaluationItem] = []
    for answer, attempt, skill, goal in (await db.execute(stmt)).all():
        items.append(
            EvaluationItem(
                state="pending" if answer.rubric_ticks is None else "scored_by_chatgpt",
                answer=_get_answer_read(answer),
                skill_attempt_id=attempt.id,
                grader=attempt.grader,
                learning_skill_id=skill.id,
                skill_title=skill.title,
                learning_goal_id=goal.id,
                goal_title=goal.title,
                submitted_at=attempt.created_at,
            )
        )
    return items


# Writes ------------------------------------------------------------------


def _get_question_citation(
    question: QuestionInput, materials: Sequence[Material]
) -> dict[str, Any] | None:
    if question.citation is None:
        return None
    if question.citation.material >= len(materials):
        raise InvalidMapError(
            f"A question cites material {question.citation.material}, but this skill has "
            f"{len(materials)} materials (counted from 0)"
        )
    material = materials[question.citation.material]
    try:
        return get_citation(material.id, material.title, material.body, question.citation.section)
    except CitationError as exc:
        raise InvalidMapError(str(exc)) from exc


def _create_questions(
    skill_id: uuid.UUID, questions: Sequence[QuestionInput], materials: Sequence[Material]
) -> list[SkillQuestion]:
    return [
        SkillQuestion(
            learning_skill_id=skill_id,
            position=index,
            kind=q.kind,
            prompt=q.prompt,
            options=q.options,
            correct_option_index=q.correct_option_index,
            rubric=q.rubric,
            citation=_get_question_citation(q, materials),
        )
        for index, q in enumerate(questions)
    ]


async def _create_map(
    db: AsyncSession, goal: LearningGoal, skills: Sequence[SkillInput], origin: MaterialOrigin
) -> None:
    by_key = {s.key: s for s in skills}
    ordered = get_topological_order({s.key: s.requires for s in skills})
    ids: dict[str, uuid.UUID] = {}
    for position, key in enumerate(ordered):
        source = by_key[key]
        skill = LearningSkill(
            id=uuid.uuid4(),
            learning_goal_id=goal.id,
            title=source.title,
            description=source.description,
            position=position,
        )
        ids[key] = skill.id
        db.add(skill)
    await db.flush()
    for key in ordered:
        source = by_key[key]
        for required in dict.fromkeys(source.requires):
            db.add(
                LearningSkillPrerequisite(
                    learning_skill_id=ids[key], prerequisite_learning_skill_id=ids[required]
                )
            )
        try:
            materials = await create_skill_materials(
                db, goal.owner_id, ids[key], goal.id, source.materials, origin
            )
        except KnowledgeNotFoundError as exc:
            raise InvalidMapError(str(exc)) from exc
        db.add_all(_create_questions(ids[key], source.questions, materials))
    await db.flush()


async def create_goal(
    db: AsyncSession, owner_id: uuid.UUID, payload: GoalCreate, origin: MaterialOrigin
) -> LearningGoal:
    goal = LearningGoal(
        id=uuid.uuid4(),
        owner_id=owner_id,
        title=payload.title,
        description=payload.description,
        status=GoalStatus.ACTIVE,
        accepted_at=_now(),
    )
    db.add(goal)
    await db.flush()
    await _create_map(db, goal, payload.skills, origin)
    await db.refresh(goal)
    return goal


async def update_goal_map(
    db: AsyncSession, goal: LearningGoal, payload: MapReplace, origin: MaterialOrigin
) -> LearningGoal:
    started = await db.scalar(
        select(SkillAttempt.id)
        .join(LearningSkill, LearningSkill.id == SkillAttempt.learning_skill_id)
        .where(LearningSkill.learning_goal_id == goal.id)
        .limit(1)
    )
    if started is not None:
        raise LearningConflictError(
            "The user has started this map, so it can't be replaced: write a new test for "
            "one skill with replace_skill_questions, or ask the user to change the map in the app"
        )
    # Materials stay in the library; only the old skills' links go.
    await db.execute(delete(LearningSkill).where(LearningSkill.learning_goal_id == goal.id))
    await _create_map(db, goal, payload.skills, origin)
    goal.updated_at = _now()
    await db.flush()
    await db.refresh(goal)
    return goal


async def delete_goal(db: AsyncSession, goal: LearningGoal) -> None:
    """Deletes the goal with its skills and attempts, and the materials its map
    created that nothing outside the goal uses (ADR 0012)."""
    await delete_materials_created_for_goal(db, goal.id)
    await db.delete(goal)
    await db.flush()


async def delete_skill(db: AsyncSession, skill: LearningSkill, goal: LearningGoal) -> None:
    """Removes one skill from a map.

    Its questions, attempts, prerequisite edges and reading links go with it
    (FK cascades); its materials stay in the library. A skill that required it
    loses that prerequisite, so it may unlock. The rest keep their order."""
    stmt = (
        select(LearningSkill)
        .where(LearningSkill.learning_goal_id == goal.id)
        .order_by(LearningSkill.position)
    )
    skills = list((await db.execute(stmt)).scalars())
    if len(skills) <= 1:
        raise LearningConflictError("A goal needs at least one skill; delete the goal instead")
    await db.delete(skill)
    await db.flush()
    for position, remaining in enumerate(s for s in skills if s.id != skill.id):
        remaining.position = position
    await db.flush()


async def _get_latest_attempt(db: AsyncSession, skill_id: uuid.UUID) -> SkillAttempt | None:
    stmt = (
        select(SkillAttempt)
        .where(SkillAttempt.learning_skill_id == skill_id)
        .order_by(SkillAttempt.created_at.desc(), SkillAttempt.id.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def update_skill_questions(
    db: AsyncSession, skill: LearningSkill, questions: Sequence[QuestionInput]
) -> None:
    """Replaces the skill's test, e.g. with new questions for a retake.
    Earlier attempts keep the questions they were asked."""
    latest = await _get_latest_attempt(db, skill.id)
    if latest is not None and latest.status is AttemptStatus.AWAITING:
        raise LearningConflictError("An attempt at this skill is still awaiting evaluation")
    # Citations point into the skill's reading list as it stands now.
    materials = await list_skill_materials(db, skill.id)
    replacement = _create_questions(skill.id, questions, materials)
    await db.execute(delete(SkillQuestion).where(SkillQuestion.learning_skill_id == skill.id))
    db.add_all(replacement)
    await db.flush()


def _update_attempt_result(
    attempt: SkillAttempt, answers: Sequence[SkillAnswer], *, is_submission: bool
) -> None:
    status, points, max_points = get_attempt_status(
        (get_answer_score(a) for a in answers), can_fail_early=is_submission
    )
    attempt.status = status
    attempt.points = points
    attempt.max_points = max_points
    attempt.resolved_at = None if status is AttemptStatus.AWAITING else _now()


async def create_attempt(
    db: AsyncSession,
    owner_id: uuid.UUID,
    skill: LearningSkill,
    goal: LearningGoal,
    payload: AttemptCreate,
) -> AttemptRead:
    status = await get_skill_status(db, skill, goal)
    if status not in (SkillStatus.AVAILABLE, SkillStatus.COMPLETED):
        raise LearningConflictError(f"This skill's test can't be taken while it is {status.value}")
    questions = (
        (
            await db.execute(
                select(SkillQuestion)
                .where(SkillQuestion.learning_skill_id == skill.id)
                .order_by(SkillQuestion.position)
            )
        )
        .scalars()
        .all()
    )
    given = {a.question_id: a for a in payload.answers}
    if len(given) != len(payload.answers) or set(given) != {q.id for q in questions}:
        raise InvalidAnswersError("Answer every question of this test exactly once")

    attempt = SkillAttempt(
        id=uuid.uuid4(),
        owner_id=owner_id,
        learning_skill_id=skill.id,
        status=AttemptStatus.AWAITING,
        grader=payload.grader,
        points=0,
        max_points=0,
    )
    answers: list[SkillAnswer] = []
    for question in questions:
        source = given[question.id]
        if question.kind is QuestionKind.CHOICE:
            options = question.options or []
            if source.chosen_option_index is None or source.chosen_option_index >= len(options):
                raise InvalidAnswersError("Pick one of the options for every choice question")
        elif not (source.text or "").strip():
            raise InvalidAnswersError("Write an answer for every open question")
        answers.append(
            SkillAnswer(
                id=uuid.uuid4(),
                skill_attempt_id=attempt.id,
                position=question.position,
                kind=question.kind,
                prompt=question.prompt,
                options=question.options,
                correct_option_index=question.correct_option_index,
                rubric=question.rubric,
                citation=question.citation,
                chosen_option_index=(
                    source.chosen_option_index if question.kind is QuestionKind.CHOICE else None
                ),
                text=source.text.strip()
                if question.kind is QuestionKind.OPEN and source.text
                else None,
            )
        )
    _update_attempt_result(attempt, answers, is_submission=True)
    db.add(attempt)
    await db.flush()
    db.add_all(answers)
    await db.flush()
    await db.refresh(attempt)
    return _get_attempt_read(attempt, skill, answers)


@dataclass
class AnswerContext:
    answer: SkillAnswer
    attempt: SkillAttempt
    skill: LearningSkill


async def get_answer_context(
    db: AsyncSession, owner_id: uuid.UUID, answer_id: uuid.UUID
) -> AnswerContext | None:
    stmt = (
        select(SkillAnswer, SkillAttempt, LearningSkill)
        .join(SkillAttempt, SkillAttempt.id == SkillAnswer.skill_attempt_id)
        .join(LearningSkill, LearningSkill.id == SkillAttempt.learning_skill_id)
        .where(SkillAnswer.id == answer_id, SkillAttempt.owner_id == owner_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    return AnswerContext(answer=row[0], attempt=row[1], skill=row[2]) if row else None


def _check_ticks(answer: SkillAnswer, ticks: Sequence[bool]) -> None:
    if answer.kind is not QuestionKind.OPEN:
        raise LearningConflictError("Only open answers are evaluated")
    if len(ticks) != len(answer.rubric or []):
        raise InvalidAnswersError(
            f"Give one tick per rubric item ({len(answer.rubric or [])}), true when it is met"
        )


async def _update_scored_attempt(db: AsyncSession, context: AnswerContext) -> AttemptRead:
    answers = (await _get_answers(db, [context.attempt.id]))[context.attempt.id]
    _update_attempt_result(context.attempt, answers, is_submission=False)
    await db.flush()
    await db.refresh(context.attempt)
    return _get_attempt_read(context.attempt, context.skill, answers)


def _check_pending(context: AnswerContext) -> None:
    if context.answer.rubric_ticks is not None:
        raise LearningConflictError("This answer is already scored")
    if context.attempt.status is not AttemptStatus.AWAITING:
        raise LearningConflictError("This attempt is no longer awaiting evaluation")


async def execute_chatgpt_evaluation(
    db: AsyncSession, context: AnswerContext, ticks: Sequence[bool], feedback: str
) -> AttemptRead:
    _check_ticks(context.answer, ticks)
    _check_pending(context)
    if context.attempt.grader is not Grader.CHATGPT:
        raise LearningConflictError("The user chose to grade this answer themselves")
    answer = context.answer
    answer.rubric_ticks = list(ticks)
    answer.chatgpt_ticks = list(ticks)
    answer.feedback = feedback.strip()
    answer.evaluated_by = Grader.CHATGPT
    answer.evaluated_at = _now()
    return await _update_scored_attempt(db, context)


async def execute_self_evaluation(
    db: AsyncSession, context: AnswerContext, ticks: Sequence[bool]
) -> AttemptRead:
    _check_ticks(context.answer, ticks)
    _check_pending(context)
    if context.attempt.grader is not Grader.SELF:
        raise LearningConflictError(
            "This answer is queued for ChatGPT. Switch the attempt to self-review first"
        )
    answer = context.answer
    answer.rubric_ticks = list(ticks)
    answer.evaluated_by = Grader.SELF
    answer.evaluated_at = _now()
    answer.confirmed_at = answer.evaluated_at
    return await _update_scored_attempt(db, context)


def _check_unconfirmed_chatgpt(answer: SkillAnswer) -> None:
    if answer.evaluated_by is not Grader.CHATGPT or answer.chatgpt_ticks is None:
        raise LearningConflictError("Only an answer ChatGPT scored can be confirmed or overridden")
    if answer.confirmed_at is not None:
        raise LearningConflictError("This score is already confirmed")


async def execute_override(
    db: AsyncSession, context: AnswerContext, ticks: Sequence[bool], reason: str
) -> AttemptRead:
    _check_ticks(context.answer, ticks)
    answer = context.answer
    _check_unconfirmed_chatgpt(answer)
    if list(ticks) == list(answer.chatgpt_ticks or []):
        raise InvalidAnswersError("Change at least one tick to override ChatGPT's score")
    answer.rubric_ticks = list(ticks)
    answer.override_reason = reason.strip()
    answer.evaluated_by = Grader.SELF
    answer.evaluated_at = _now()
    answer.confirmed_at = answer.evaluated_at
    return await _update_scored_attempt(db, context)


async def execute_confirm(db: AsyncSession, context: AnswerContext) -> AttemptRead:
    _check_unconfirmed_chatgpt(context.answer)
    context.answer.confirmed_at = _now()
    return await _update_scored_attempt(db, context)


async def get_attempt(
    db: AsyncSession, owner_id: uuid.UUID, attempt_id: uuid.UUID
) -> tuple[SkillAttempt, LearningSkill] | None:
    stmt = (
        select(SkillAttempt, LearningSkill)
        .join(LearningSkill, LearningSkill.id == SkillAttempt.learning_skill_id)
        .where(SkillAttempt.id == attempt_id, SkillAttempt.owner_id == owner_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    return (row[0], row[1]) if row else None


async def update_attempt_self_review(
    db: AsyncSession, attempt: SkillAttempt, skill: LearningSkill
) -> AttemptRead:
    """Moves an attempt's unscored open answers from ChatGPT to the user."""
    if attempt.status is not AttemptStatus.AWAITING:
        raise LearningConflictError("This attempt is no longer awaiting evaluation")
    if attempt.grader is Grader.SELF:
        raise LearningConflictError("This attempt is already in self-review")
    attempt.grader = Grader.SELF
    await db.flush()
    await db.refresh(attempt)
    answers = (await _get_answers(db, [attempt.id]))[attempt.id]
    return _get_attempt_read(attempt, skill, answers)
