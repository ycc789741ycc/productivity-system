"""The learning-map tools ChatGPT sees (ADRs 0009, 0013).

ChatGPT plans: it turns a goal the user discussed into a map of skills with
prerequisites and a short test per skill, ready to learn at once in the web
app. It may also grade: it reads the queue of open answers the
user asked it to grade and scores each by ticking its rubric.

It never acts as the learner. Taking a test, deleting a skill or goal, and confirming
or overriding a score happen only in the web app; the backend refuses a
token on those routes.

The limits below mirror the backend's so ChatGPT learns them from the schema;
the backend still validates everything and is the authority.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

from productivity_system_mcp.audit import ToolCallAudit
from productivity_system_mcp.backend_client import BackendClient, BackendRejectedError
from productivity_system_mcp.knowledge_tools import SourceInput
from productivity_system_mcp.ticket_tools import (
    RETRY_READ,
    execute_call,
    get_annotations,
    get_ticket_rejection_message,
)

MAX_SKILLS = 50
MAX_QUESTIONS = 10
MAX_SKILL_MATERIALS = 10
ShortText = Annotated[str, Field(min_length=1, max_length=300)]

LEARNING_INSTRUCTIONS = """\
Learning maps: when the user wants to learn something, first discuss the goal: \
what they already know, how much time they have, how they like to learn. \
Then propose a map of skills (usually 4 to 15), each with prerequisites \
("requires", by key) so the map reads from basics to advanced, and a short \
test per skill: two to five Choice questions plus one Open question whose \
rubric lists what a good answer covers, one point per item (two to four \
items). Every skill needs at least one material to read before its test (see \
Reading materials), and each question should cite the material and section \
it draws on. Show the user the map and get their go-ahead, then call \
create_learning_map. It is ready to learn at once in the web app under Learn \
> Goals; nobody needs to accept it. Until the user takes a test in it, \
revise_learning_map replaces the whole map; after that, use \
replace_skill_questions to write a fresh test for one skill (for example \
after a failed attempt), and the user changes the map itself (deleting \
skills) in the app.

Grading: the user may ask you to evaluate their pending Learn answers. Call \
list_pending_evaluations, then for each answer call submit_evaluation with \
one tick per rubric item, true only when the answer clearly covers it, and \
short feedback naming what is missing. The score is the number of ticks; the \
user can confirm or override it in the app. Never take tests for the user.
"""

RETRY_CREATE_MAP = (
    "The map may or may not have been saved. Call list_learning_goals before creating it "
    "again so you do not save it twice."
)
RETRY_WRITE = "The change may or may not have been saved. Check with get_learning_goal first."
RETRY_EVALUATE = (
    "The score may or may not have been saved. Call list_pending_evaluations: an answer "
    "that is no longer listed was scored."
)

GoalId = Annotated[uuid.UUID, Field(description="The goal's id, from list_learning_goals.")]
SkillId = Annotated[uuid.UUID, Field(description="The skill's id, from get_learning_goal.")]
AnswerId = Annotated[
    uuid.UUID, Field(description="The answer's id, from list_pending_evaluations.")
]


class CitationInput(BaseModel):
    """The material a question draws on, so a failed attempt can point the
    user at what to review."""

    model_config = ConfigDict(extra="forbid")

    material: Annotated[
        int,
        Field(
            ge=0,
            lt=MAX_SKILL_MATERIALS,
            description="Which of the skill's materials, counted from 0 in its list.",
        ),
    ]
    section: (
        Annotated[
            str,
            Field(
                min_length=1,
                max_length=200,
                description="A section of it: the slug or the words of its ## heading.",
            ),
        ]
        | None
    ) = None


class SkillMaterialInput(BaseModel):
    """Either material_id (an existing material, from search_materials) or a new
    material written out: title, Markdown body, sources and tags."""

    model_config = ConfigDict(extra="forbid")

    material_id: uuid.UUID | None = None
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    body: (
        Annotated[
            str, Field(max_length=100_000, description="Markdown, organised under ## headings.")
        ]
        | None
    ) = None
    sources: Annotated[list[SourceInput], Field(max_length=20)] = Field(default_factory=list)
    tags: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=50)]], Field(max_length=20)
    ] = Field(default_factory=list)


class QuestionInput(BaseModel):
    """A Choice question has options and correct_option_index; an Open question
    has a rubric (one point per item)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["Choice", "Open"]
    prompt: Annotated[str, Field(min_length=1, max_length=2000)]
    options: Annotated[list[ShortText], Field(min_length=2, max_length=6)] | None = None
    correct_option_index: Annotated[int, Field(ge=0)] | None = None
    rubric: Annotated[list[ShortText], Field(min_length=1, max_length=6)] | None = None
    citation: CitationInput | None = None


class SkillInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Annotated[
        str,
        Field(
            min_length=1,
            max_length=64,
            description="Your short name for the skill in this map, e.g. 'databases'.",
        ),
    ]
    title: Annotated[str, Field(min_length=1, max_length=200)]
    description: Annotated[str, Field(max_length=5000)] | None = None
    requires: Annotated[
        list[str], Field(max_length=10, description="Keys of the skills to learn first.")
    ] = Field(default_factory=list)
    questions: Annotated[list[QuestionInput], Field(min_length=1, max_length=MAX_QUESTIONS)]
    materials: Annotated[
        list[SkillMaterialInput],
        Field(
            min_length=1,
            max_length=MAX_SKILL_MATERIALS,
            description=(
                "What to read before the test, in order; at least one. Reuse the user's "
                "materials by material_id where they fit."
            ),
        ),
    ]


class MapReceipt(BaseModel):
    goal_id: str
    title: str
    status: str
    skill_count: int
    next_step: str


class EvaluationReceipt(BaseModel):
    answer_id: str
    points: int
    max_points: int
    attempt_status: str


def _dump(items: list[SkillInput] | list[QuestionInput]) -> list[dict[str, Any]]:
    return [
        item.model_dump(mode="json", exclude_none=True, exclude_defaults=True) for item in items
    ]


def _get_map_receipt(goal: dict[str, Any], next_step: str) -> MapReceipt:
    return MapReceipt(
        goal_id=str(goal["id"]),
        title=str(goal["title"]),
        status=str(goal["status"]),
        skill_count=len(goal["skills"]),
        next_step=next_step,
    )


async def _execute_learning_call[T](
    tool: str, if_unavailable: str, not_found: str, call: Callable[[ToolCallAudit], Awaitable[T]]
) -> T:
    async def guarded(audit: ToolCallAudit) -> T:
        try:
            return await call(audit)
        except BackendRejectedError as exc:
            if exc.status_code == 404:
                raise ToolError(not_found) from exc
            raise ToolError(get_ticket_rejection_message(exc)) from exc

    return await execute_call(tool, if_unavailable, guarded)


def create_learning_tools(server: MCPServer, backend: BackendClient) -> None:
    """Register the learning-map tools on ``server``."""

    @server.tool(
        name="list_learning_goals",
        title="List learning goals",
        annotations=get_annotations("List learning goals", is_read_only=True),
    )
    async def list_learning_goals() -> dict[str, Any]:
        """The user's learning goals, newest first, with how many skills each has
        and how many are completed, awaiting evaluation or available."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.list_learning_goals(request_id=audit.trace_id)
            audit.item_count = len(body["items"])
            return body

        return await _execute_learning_call(
            "list_learning_goals", RETRY_READ, "No such goal.", call
        )

    @server.tool(
        name="get_learning_goal",
        title="Get a learning goal",
        annotations=get_annotations("Get a learning goal", is_read_only=True),
    )
    async def get_learning_goal(goal_id: GoalId) -> dict[str, Any]:
        """One goal's map: each skill's status (Locked, Available, Awaiting
        evaluation or Completed), prerequisites, test size, attempts and best
        score."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.get_learning_goal(
                str(goal_id), request_id=audit.trace_id
            )
            audit.item_count = len(body["skills"])
            return body

        return await _execute_learning_call(
            "get_learning_goal",
            RETRY_READ,
            "No such goal. Use list_learning_goals to find the right id.",
            call,
        )

    @server.tool(
        name="create_learning_map",
        title="Save a learning map",
        annotations=get_annotations("Save a learning map", is_read_only=False, is_idempotent=False),
    )
    async def create_learning_map(
        title: Annotated[str, Field(min_length=1, max_length=200)],
        skills: Annotated[list[SkillInput], Field(min_length=1, max_length=MAX_SKILLS)],
        description: Annotated[str, Field(max_length=5000)] | None = None,
    ) -> MapReceipt:
        """Save a new learning goal with its map of skills and tests. It is ready
        to learn at once in the web app. Only call after the user agreed to the
        map you showed them."""
        payload: dict[str, Any] = {"title": title, "skills": _dump(skills)}
        if description is not None:
            payload["description"] = description

        async def call(audit: ToolCallAudit) -> MapReceipt:
            goal = await backend.create_learning_goal(payload, request_id=audit.trace_id)
            audit.item_count = len(skills)
            return _get_map_receipt(
                goal,
                "The map is ready to learn in the web app, under Learn > Goals.",
            )

        return await _execute_learning_call(
            "create_learning_map", RETRY_CREATE_MAP, "No such goal.", call
        )

    @server.tool(
        name="revise_learning_map",
        title="Revise a learning map",
        annotations=get_annotations("Revise a learning map", is_read_only=False),
    )
    async def revise_learning_map(
        goal_id: GoalId,
        skills: Annotated[list[SkillInput], Field(min_length=1, max_length=MAX_SKILLS)],
    ) -> MapReceipt:
        """Replace a goal's whole map. Refused once the user has taken a test in
        it: then write a new test for one skill with replace_skill_questions."""

        async def call(audit: ToolCallAudit) -> MapReceipt:
            goal = await backend.update_learning_map(
                str(goal_id), _dump(skills), request_id=audit.trace_id
            )
            audit.item_count = len(skills)
            return _get_map_receipt(goal, "The revised map is ready in the web app.")

        return await _execute_learning_call(
            "revise_learning_map",
            RETRY_WRITE,
            "No such goal. Use list_learning_goals to find the right id.",
            call,
        )

    @server.tool(
        name="replace_skill_questions",
        title="Write a new skill test",
        annotations=get_annotations("Write a new skill test", is_read_only=False),
    )
    async def replace_skill_questions(
        skill_id: SkillId,
        questions: Annotated[list[QuestionInput], Field(min_length=1, max_length=MAX_QUESTIONS)],
    ) -> dict[str, Any]:
        """Replace one skill's test, e.g. with fresh questions for a retake.
        Earlier attempts keep the questions they were asked. Refused while an
        attempt at the skill awaits evaluation."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.update_skill_questions(
                str(skill_id), _dump(questions), request_id=audit.trace_id
            )
            audit.item_count = len(questions)
            return body

        return await _execute_learning_call(
            "replace_skill_questions",
            RETRY_WRITE,
            "No such skill. Use get_learning_goal to find the right id.",
            call,
        )

    @server.tool(
        name="list_pending_evaluations",
        title="List answers to evaluate",
        annotations=get_annotations("List answers to evaluate", is_read_only=True),
    )
    async def list_pending_evaluations() -> dict[str, Any]:
        """Open answers the user asked ChatGPT to grade and that nobody has scored
        yet, oldest first: the question, its rubric and the user's answer."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body = await backend.list_learning_evaluations(
                {"state": "pending", "grader": "ChatGPT"}, request_id=audit.trace_id
            )
            items = [
                {
                    "answer_id": item["answer"]["id"],
                    "goal_title": item["goal_title"],
                    "skill_title": item["skill_title"],
                    "question": item["answer"]["prompt"],
                    "rubric": item["answer"]["rubric"],
                    "answer": item["answer"]["text"],
                    "submitted_at": item["submitted_at"],
                }
                for item in body["items"]
            ]
            audit.item_count = len(items)
            return {"items": items}

        return await _execute_learning_call(
            "list_pending_evaluations", RETRY_READ, "Nothing found.", call
        )

    @server.tool(
        name="submit_evaluation",
        title="Score an answer",
        annotations=get_annotations("Score an answer", is_read_only=False),
    )
    async def submit_evaluation(
        answer_id: AnswerId,
        rubric_ticks: Annotated[
            list[bool],
            Field(
                min_length=1,
                max_length=6,
                description="One per rubric item, in order: true when the answer covers it.",
            ),
        ],
        feedback: Annotated[
            str,
            Field(min_length=1, max_length=2000, description="What is missing, in a sentence."),
        ],
    ) -> EvaluationReceipt:
        """Score one open answer by ticking its rubric. The score is the number of
        ticks and counts at once; the user can confirm or override it."""

        async def call(audit: ToolCallAudit) -> EvaluationReceipt:
            attempt = await backend.create_chatgpt_evaluation(
                str(answer_id),
                {"rubric_ticks": rubric_ticks, "feedback": feedback},
                request_id=audit.trace_id,
            )
            answer = next(a for a in attempt["answers"] if str(a["id"]) == str(answer_id))
            audit.extra["points"] = answer["points"]
            return EvaluationReceipt(
                answer_id=str(answer_id),
                points=int(answer["points"]),
                max_points=int(answer["max_points"]),
                attempt_status=str(attempt["status"]),
            )

        return await _execute_learning_call(
            "submit_evaluation",
            RETRY_EVALUATE,
            "No such answer. Use list_pending_evaluations to find the right id.",
            call,
        )
