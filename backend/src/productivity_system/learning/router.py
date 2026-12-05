"""Learning goal, skill test and evaluation routes (ADR 0009).

Token access, so ChatGPT can plan and grade but never act as the learner:

- ``learn:read``: goals, a skill's test and its attempts.
- ``learn:write``: create a goal as a Draft, replace a Draft's map, replace
  a skill's questions.
- ``learn:evaluate``: the evaluation queue, and scoring an open answer. The
  ChatGPT score route takes a token only, never the session cookie.

Accepting or deleting a goal, taking a test, switching an attempt from
ChatGPT to self-review, grading your own answer and confirming or
overriding ChatGPT's score are cookie-only.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens import ApiTokenScope, require_scope, require_token_scope
from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.db import get_session
from productivity_system.knowledge.library import get_request_origin
from productivity_system.learning.models import Grader, LearningGoal, LearningSkill
from productivity_system.learning.schemas import (
    AttemptCreate,
    AttemptListResponse,
    AttemptRead,
    ChatGPTEvaluation,
    EvaluationListResponse,
    EvaluationOverride,
    EvaluationState,
    GoalCreate,
    GoalListResponse,
    GoalRead,
    MapReplace,
    QuestionsReplace,
    SelfEvaluation,
    SkillTestRead,
)
from productivity_system.learning.service import (
    AnswerContext,
    InvalidAnswersError,
    InvalidMapError,
    LearningConflictError,
    create_attempt,
    create_goal,
    delete_goal,
    delete_skill,
    execute_chatgpt_evaluation,
    execute_confirm,
    execute_override,
    execute_self_evaluation,
    get_answer_context,
    get_attempt,
    get_goal,
    get_goal_read,
    get_skill,
    get_skill_test,
    list_attempts,
    list_evaluations,
    list_goal_summaries,
    update_attempt_self_review,
    update_goal_accepted,
    update_goal_map,
    update_skill_questions,
)

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
ReaderDep = Annotated[User, Depends(require_scope(ApiTokenScope.LEARN_READ))]
WriterDep = Annotated[User, Depends(require_scope(ApiTokenScope.LEARN_WRITE))]
EvaluatorDep = Annotated[User, Depends(require_scope(ApiTokenScope.LEARN_EVALUATE))]
ChatGPTDep = Annotated[User, Depends(require_token_scope(ApiTokenScope.LEARN_EVALUATE))]

goals_router = APIRouter(prefix="/learning-goals", tags=["learning"])
skills_router = APIRouter(prefix="/learning-skills", tags=["learning"])
evaluations_router = APIRouter(prefix="/learning-evaluations", tags=["learning"])
answers_router = APIRouter(prefix="/learning-answers", tags=["learning"])
attempts_router = APIRouter(prefix="/learning-attempts", tags=["learning"])


def _conflict(exc: LearningConflictError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _unprocessable(exc: InvalidAnswersError | InvalidMapError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


async def _require_goal(db: AsyncSession, user: User, goal_id: uuid.UUID) -> LearningGoal:
    goal = await get_goal(db, user.id, goal_id)
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")
    return goal


async def _require_skill(
    db: AsyncSession, user: User, skill_id: uuid.UUID
) -> tuple[LearningSkill, LearningGoal]:
    found = await get_skill(db, user.id, skill_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
    return found


@goals_router.get("", response_model=GoalListResponse)
async def list_goals_endpoint(db: DbDep, current_user: ReaderDep) -> GoalListResponse:
    return GoalListResponse(items=await list_goal_summaries(db, current_user.id))


@goals_router.post("", response_model=GoalRead, status_code=status.HTTP_201_CREATED)
async def create_goal_endpoint(
    payload: GoalCreate, request: Request, db: DbDep, current_user: WriterDep
) -> GoalRead:
    try:
        goal = await create_goal(db, current_user.id, payload, get_request_origin(request))
    except InvalidMapError as exc:
        raise _unprocessable(exc) from exc
    return await get_goal_read(db, goal)


@goals_router.get("/{goal_id}", response_model=GoalRead)
async def get_goal_endpoint(goal_id: uuid.UUID, db: DbDep, current_user: ReaderDep) -> GoalRead:
    return await get_goal_read(db, await _require_goal(db, current_user, goal_id))


@goals_router.put("/{goal_id}/map", response_model=GoalRead)
async def update_goal_map_endpoint(
    goal_id: uuid.UUID, payload: MapReplace, request: Request, db: DbDep, current_user: WriterDep
) -> GoalRead:
    goal = await _require_goal(db, current_user, goal_id)
    try:
        goal = await update_goal_map(db, goal, payload, get_request_origin(request))
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidMapError as exc:
        raise _unprocessable(exc) from exc
    return await get_goal_read(db, goal)


@goals_router.post("/{goal_id}/accept", response_model=GoalRead)
async def accept_goal_endpoint(goal_id: uuid.UUID, db: DbDep, current_user: UserDep) -> GoalRead:
    goal = await _require_goal(db, current_user, goal_id)
    try:
        goal = await update_goal_accepted(db, goal)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    return await get_goal_read(db, goal)


@goals_router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal_endpoint(goal_id: uuid.UUID, db: DbDep, current_user: UserDep) -> Response:
    await delete_goal(db, await _require_goal(db, current_user, goal_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@skills_router.delete("/{skill_id}", response_model=GoalRead)
async def delete_skill_endpoint(skill_id: uuid.UUID, db: DbDep, current_user: UserDep) -> GoalRead:
    """Cookie-only, like deleting a goal (ADR 0009): returns the map without it."""
    skill, goal = await _require_skill(db, current_user, skill_id)
    try:
        await delete_skill(db, skill, goal)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    return await get_goal_read(db, goal)


@skills_router.get("/{skill_id}/test", response_model=SkillTestRead)
async def get_skill_test_endpoint(
    skill_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> SkillTestRead:
    skill, goal = await _require_skill(db, current_user, skill_id)
    return await get_skill_test(db, skill, goal)


@skills_router.put("/{skill_id}/questions", response_model=SkillTestRead)
async def update_skill_questions_endpoint(
    skill_id: uuid.UUID, payload: QuestionsReplace, db: DbDep, current_user: WriterDep
) -> SkillTestRead:
    skill, goal = await _require_skill(db, current_user, skill_id)
    try:
        await update_skill_questions(db, skill, payload.questions)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidMapError as exc:
        raise _unprocessable(exc) from exc
    return await get_skill_test(db, skill, goal)


@skills_router.get("/{skill_id}/attempts", response_model=AttemptListResponse)
async def list_attempts_endpoint(
    skill_id: uuid.UUID, db: DbDep, current_user: ReaderDep
) -> AttemptListResponse:
    skill, _goal = await _require_skill(db, current_user, skill_id)
    return AttemptListResponse(items=await list_attempts(db, skill))


@skills_router.post(
    "/{skill_id}/attempts", response_model=AttemptRead, status_code=status.HTTP_201_CREATED
)
async def create_attempt_endpoint(
    skill_id: uuid.UUID, payload: AttemptCreate, db: DbDep, current_user: UserDep
) -> AttemptRead:
    skill, goal = await _require_skill(db, current_user, skill_id)
    try:
        return await create_attempt(db, current_user.id, skill, goal, payload)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidAnswersError as exc:
        raise _unprocessable(exc) from exc


@evaluations_router.get("", response_model=EvaluationListResponse)
async def list_evaluations_endpoint(
    db: DbDep,
    current_user: EvaluatorDep,
    state: Annotated[EvaluationState | None, Query()] = None,
    grader: Annotated[Grader | None, Query()] = None,
) -> EvaluationListResponse:
    items = await list_evaluations(db, current_user.id, state=state, grader=grader)
    return EvaluationListResponse(items=items)


async def _require_answer_context(
    db: AsyncSession, user: User, answer_id: uuid.UUID
) -> AnswerContext:
    context = await get_answer_context(db, user.id, answer_id)
    if context is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Answer not found")
    return context


@answers_router.post("/{answer_id}/chatgpt-evaluation", response_model=AttemptRead)
async def chatgpt_evaluation_endpoint(
    answer_id: uuid.UUID, payload: ChatGPTEvaluation, db: DbDep, current_user: ChatGPTDep
) -> AttemptRead:
    context = await _require_answer_context(db, current_user, answer_id)
    try:
        return await execute_chatgpt_evaluation(db, context, payload.rubric_ticks, payload.feedback)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidAnswersError as exc:
        raise _unprocessable(exc) from exc


@answers_router.post("/{answer_id}/self-evaluation", response_model=AttemptRead)
async def self_evaluation_endpoint(
    answer_id: uuid.UUID, payload: SelfEvaluation, db: DbDep, current_user: UserDep
) -> AttemptRead:
    context = await _require_answer_context(db, current_user, answer_id)
    try:
        return await execute_self_evaluation(db, context, payload.rubric_ticks)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidAnswersError as exc:
        raise _unprocessable(exc) from exc


@answers_router.post("/{answer_id}/override", response_model=AttemptRead)
async def override_endpoint(
    answer_id: uuid.UUID, payload: EvaluationOverride, db: DbDep, current_user: UserDep
) -> AttemptRead:
    context = await _require_answer_context(db, current_user, answer_id)
    try:
        return await execute_override(db, context, payload.rubric_ticks, payload.reason)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
    except InvalidAnswersError as exc:
        raise _unprocessable(exc) from exc


@answers_router.post("/{answer_id}/confirm", response_model=AttemptRead)
async def confirm_endpoint(answer_id: uuid.UUID, db: DbDep, current_user: UserDep) -> AttemptRead:
    context = await _require_answer_context(db, current_user, answer_id)
    try:
        return await execute_confirm(db, context)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc


@attempts_router.post("/{attempt_id}/self-review", response_model=AttemptRead)
async def self_review_endpoint(
    attempt_id: uuid.UUID, db: DbDep, current_user: UserDep
) -> AttemptRead:
    found = await get_attempt(db, current_user.id, attempt_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found")
    try:
        return await update_attempt_self_review(db, *found)
    except LearningConflictError as exc:
        raise _conflict(exc) from exc
