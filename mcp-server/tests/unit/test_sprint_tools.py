"""Sprint tools against a mocked backend, in process: no network (ADR 0008)."""

import json
from typing import Any

import httpx
from mcp import Client

from productivity_system_mcp.ticket_tools import MAX_LISTED_DESCRIPTION_CHARS
from productivity_system_mcp.tools import create_server
from tests.conftest import build_settings

SPRINT_ID = "9d1c4f5e-7a1b-4c3d-8e2f-0a1b2c3d4e5f"
TICKET_ID = "3f2b8f0e-5d0c-4a52-9a8e-2c4f1b7a9d10"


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


async def test_tool_hints() -> None:
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    planning = tools["get_sprint_planning"].annotations
    assert planning is not None and planning.read_only_hint is True
    propose = tools["propose_sprint_plan"].annotations
    assert propose is not None and propose.read_only_hint is False
    assert propose.destructive_hint is False
    assert not any("apply" in name for name in tools)


async def test_planning_joins_overview_backlog_and_sprint_tickets() -> None:
    long = "x" * (MAX_LISTED_DESCRIPTION_CHARS + 10)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/sprints/overview"):
            return httpx.Response(
                200,
                json={
                    "active": None,
                    "planned": {"id": SPRINT_ID},
                    "forecast": {"forecast_hours": 15},
                },
            )
        if path.endswith("/backlog"):
            return httpx.Response(200, json={"items": [{"id": "b1", "description": long}]})
        if path.endswith(f"/sprints/{SPRINT_ID}/tickets"):
            return httpx.Response(200, json={"items": [{"id": "s1", "description": None}]})
        return httpx.Response(404)

    result, requests = await _call(handler, "get_sprint_planning")

    assert result.is_error is False
    out = result.structured_content
    assert out["forecast"] == {"forecast_hours": 15}
    assert len(out["backlog"][0]["description"]) == MAX_LISTED_DESCRIPTION_CHARS
    assert out["planned_tickets"] == [{"id": "s1", "description": None}]
    assert "active_tickets" not in out
    assert [r.method for r in requests] == ["GET", "GET", "GET"]


async def test_propose_sends_the_plan_and_reports_next_step() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        return httpx.Response(
            201,
            json={
                "id": "p1",
                "sprint_id": SPRINT_ID,
                "entries": body["entries"],
                "capacity_adjustment_hours": -1.5,
            },
        )

    result, requests = await _call(
        handler,
        "propose_sprint_plan",
        {
            "sprint_id": SPRINT_ID,
            "capacity_adjustment_minutes": -90,
            "capacity_adjustment_note": "Meetings",
            "entries": [
                {"ticket_id": TICKET_ID, "is_in_sprint": True, "reasons": ["Due Dec 3"]},
                {"new_ticket": {"title": "Reply", "estimate_minutes": 60}, "is_in_sprint": True},
            ],
        },
    )

    assert result.is_error is False, result.content
    assert result.structured_content["proposal_id"] == "p1"
    assert result.structured_content["entry_count"] == 2
    assert "Backlog" in result.structured_content["next_step"]
    [request] = requests
    assert request.method == "POST"
    assert request.url.path == f"/api/v1/sprints/{SPRINT_ID}/proposals"
    sent = json.loads(request.content)
    assert sent["capacity_adjustment_minutes"] == -90
    assert sent["entries"][1] == {
        "new_ticket": {"title": "Reply", "priority": "Medium", "estimate_minutes": 60},
        "is_in_sprint": True,
        "reasons": [],
    }
    assert "summary" not in sent


async def test_entry_with_both_targets_never_reaches_the_backend() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(201),
        "propose_sprint_plan",
        {
            "sprint_id": SPRINT_ID,
            "entries": [
                {"ticket_id": TICKET_ID, "new_ticket": {"title": "x"}, "is_in_sprint": True}
            ],
        },
    )
    assert result.is_error is True
    assert requests == []


async def test_backend_rejection_is_reported() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(409, json={"detail": "Sprint 3 is closed"}),
        "propose_sprint_plan",
        {"sprint_id": SPRINT_ID, "entries": [], "capacity_adjustment_minutes": 60},
    )
    assert result.is_error is True
    assert "Sprint 3 is closed" in result.content[0].text
