"""Learning-map tools against a mocked backend, in process: no network (ADR 0009)."""

import json
from typing import Any

import httpx
from mcp import Client

from productivity_system_mcp.tools import create_server
from tests.conftest import build_settings

GOAL_ID = "9d1c4f5e-7a1b-4c3d-8e2f-0a1b2c3d4e5f"
SKILL_ID = "3f2b8f0e-5d0c-4a52-9a8e-2c4f1b7a9d10"
ANSWER_ID = "6a7b8c9d-1e2f-4a3b-8c4d-5e6f7a8b9c0d"

SKILLS: list[dict[str, Any]] = [
    {
        "key": "programming",
        "title": "Programming",
        "materials": [{"title": "Programming basics", "body": "## Variables\nNames for values."}],
        "questions": [
            {
                "kind": "Choice",
                "prompt": "Q",
                "options": ["A", "B"],
                "correct_option_index": 1,
            }
        ],
    },
    {
        "key": "backend",
        "title": "Backend",
        "requires": ["programming"],
        "materials": [{"material_id": "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6"}],
        "questions": [{"kind": "Open", "prompt": "Explain", "rubric": ["One", "Two"]}],
    },
]


async def _call(handler: Any, tool: str, args: dict[str, Any] | None = None) -> Any:
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        response: httpx.Response = handler(request)
        return response

    server = create_server(build_settings(), transport=httpx.MockTransport(record))
    async with Client(server) as client:
        result = await client.call_tool(tool, args or {})
    return result, requests


def _goal(**overrides: Any) -> dict[str, Any]:
    return {"id": GOAL_ID, "title": "Path", "status": "Active", "skills": [{}, {}], **overrides}


async def test_tool_hints_never_let_chatgpt_act_as_the_learner() -> None:
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    for name in ("list_learning_goals", "get_learning_goal", "list_pending_evaluations"):
        annotations = tools[name].annotations
        assert annotations is not None and annotations.read_only_hint is True
    create = tools["create_learning_map"].annotations
    assert create is not None and create.read_only_hint is False
    assert create.idempotent_hint is False
    for word in ("accept", "attempt", "confirm", "override"):
        assert not any(word in name for name in tools)


async def test_create_learning_map_sends_the_whole_map() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(201, json=_goal()),
        "create_learning_map",
        {"title": "Path", "description": "Why", "skills": SKILLS},
    )

    assert not result.is_error
    sent = json.loads(requests[0].content)
    assert requests[0].method == "POST"
    assert requests[0].url.path == "/api/v1/learning-goals"
    assert sent["title"] == "Path"
    assert sent["skills"][1]["requires"] == ["programming"]
    # Absent fields stay absent rather than null.
    assert "options" not in sent["skills"][1]["questions"][0]
    receipt = result.structured_content
    assert receipt["status"] == "Active"
    assert receipt["skill_count"] == 2
    assert "Learn > Goals" in receipt["next_step"]


async def test_backend_validation_errors_reach_chatgpt() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={
                "detail": [{"loc": ["body", "skills"], "msg": "skill prerequisites form a cycle"}]
            },
        )

    result, _ = await _call(handler, "create_learning_map", {"title": "Path", "skills": SKILLS})

    assert result.is_error
    assert "cycle" in result.content[0].text


async def test_revise_names_a_missing_goal() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(404, json={"detail": "Goal not found"}),
        "revise_learning_map",
        {"goal_id": GOAL_ID, "skills": SKILLS},
    )

    assert requests[0].method == "PUT"
    assert requests[0].url.path == f"/api/v1/learning-goals/{GOAL_ID}/map"
    assert result.is_error
    assert "list_learning_goals" in result.content[0].text


async def test_replace_skill_questions() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(200, json={"learning_skill_id": SKILL_ID, "questions": []}),
        "replace_skill_questions",
        {"skill_id": SKILL_ID, "questions": SKILLS[0]["questions"]},
    )

    assert not result.is_error
    assert requests[0].url.path == f"/api/v1/learning-skills/{SKILL_ID}/questions"
    assert json.loads(requests[0].content)["questions"][0]["correct_option_index"] == 1


async def test_pending_evaluations_lists_only_chatgpt_answers() -> None:
    body = {
        "items": [
            {
                "state": "pending",
                "answer": {
                    "id": ANSWER_ID,
                    "prompt": "Explain",
                    "rubric": ["One", "Two"],
                    "text": "My answer",
                },
                "goal_title": "Path",
                "skill_title": "Backend",
                "submitted_at": "2026-11-22T09:00:00Z",
            }
        ]
    }
    result, requests = await _call(
        lambda r: httpx.Response(200, json=body), "list_pending_evaluations"
    )

    params = dict(requests[0].url.params)
    assert params == {"state": "pending", "grader": "ChatGPT"}
    item = result.structured_content["items"][0]
    assert item == {
        "answer_id": ANSWER_ID,
        "goal_title": "Path",
        "skill_title": "Backend",
        "question": "Explain",
        "rubric": ["One", "Two"],
        "answer": "My answer",
        "submitted_at": "2026-11-22T09:00:00Z",
    }


async def test_submit_evaluation_reports_the_score() -> None:
    attempt = {
        "status": "Passed",
        "answers": [
            {"id": "other", "points": 1, "max_points": 1},
            {"id": ANSWER_ID, "points": 2, "max_points": 2},
        ],
    }
    result, requests = await _call(
        lambda r: httpx.Response(200, json=attempt),
        "submit_evaluation",
        {"answer_id": ANSWER_ID, "rubric_ticks": [True, True], "feedback": "Covers both."},
    )

    assert requests[0].url.path == f"/api/v1/learning-answers/{ANSWER_ID}/chatgpt-evaluation"
    assert json.loads(requests[0].content) == {
        "rubric_ticks": [True, True],
        "feedback": "Covers both.",
    }
    assert result.structured_content == {
        "answer_id": ANSWER_ID,
        "points": 2,
        "max_points": 2,
        "attempt_status": "Passed",
    }


async def test_submit_evaluation_conflict_is_explained() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(409, json={"detail": "This answer is already scored"}),
        "submit_evaluation",
        {"answer_id": ANSWER_ID, "rubric_ticks": [True], "feedback": "x"},
    )

    assert result.is_error
    assert "already scored" in result.content[0].text


async def test_a_skill_without_reading_is_refused_before_the_backend() -> None:
    bare = [{key: value for key, value in skill.items() if key != "materials"} for skill in SKILLS]

    result, requests = await _call(
        lambda r: httpx.Response(201, json={}),
        "create_learning_map",
        {"title": "Path", "skills": bare},
    )

    assert result.is_error
    assert requests == []
