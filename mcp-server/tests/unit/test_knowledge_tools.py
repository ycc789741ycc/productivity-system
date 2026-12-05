"""Reading-material tools against a mocked backend, in process: no network (ADR 0012)."""

import json
from typing import Any

import httpx
from mcp import Client

from productivity_system_mcp.tools import create_server
from tests.conftest import build_settings

MATERIAL_ID = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6"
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


def _saved(**overrides: Any) -> dict[str, Any]:
    return {
        "id": MATERIAL_ID,
        "title": "MVCC and vacuum",
        "sections": [{"slug": "the-xmin-horizon", "title": "The xmin horizon"}],
        "tickets": [{"id": TICKET_ID, "title": "Slow query", "status": "Open"}],
        **overrides,
    }


async def test_hints_mark_reads_and_writes_and_no_curating_tools() -> None:
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    for name in ("search_materials", "get_material"):
        annotations = tools[name].annotations
        assert annotations is not None and annotations.read_only_hint is True
    save = tools["save_material"].annotations
    assert save is not None and save.read_only_hint is False and save.idempotent_hint is False
    update = tools["update_material"].annotations
    assert update is not None and update.read_only_hint is False
    for word in ("delete", "mark", "link_material"):
        assert not any(word in name for name in tools)


async def test_save_material_sends_the_material_and_links() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(201, json=_saved()),
        "save_material",
        {
            "title": "MVCC and vacuum",
            "body": "## The xmin horizon\nVACUUM waits.",
            "sources": [{"url": "https://www.postgresql.org/docs/current/mvcc.html"}],
            "tags": ["postgres"],
            "ticket_ids": [TICKET_ID],
        },
    )

    assert not result.is_error
    assert result.structured_content == {
        "material_id": MATERIAL_ID,
        "title": "MVCC and vacuum",
        "sections": ["the-xmin-horizon"],
        "linked_ticket_ids": [TICKET_ID],
        "notes": [],
    }
    (request,) = requests
    assert request.method == "POST" and request.url.path == "/api/v1/materials"
    assert json.loads(request.content) == {
        "title": "MVCC and vacuum",
        "body": "## The xmin horizon\nVACUUM waits.",
        "sources": [{"url": "https://www.postgresql.org/docs/current/mvcc.html"}],
        "tags": ["postgres"],
        "ticket_ids": [TICKET_ID],
    }


async def test_saving_an_image_link_warns_it_is_not_kept() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(201, json=_saved(tickets=[])),
        "save_material",
        {"title": "Chart", "body": "![latency](https://files.example.com/chart.png)"},
    )

    assert not result.is_error
    (note,) = result.structured_content["notes"]
    assert "mermaid" in note


async def test_search_materials_forwards_filters() -> None:
    body = {"items": [], "total": 0}
    result, requests = await _call(
        lambda r: httpx.Response(200, json=body),
        "search_materials",
        {"query": " xmin ", "tag": "postgres", "read": "unread", "limit": 5},
    )

    assert not result.is_error
    (request,) = requests
    assert dict(request.url.params) == {
        "q": "xmin",
        "tag": "postgres",
        "read": "unread",
        "limit": "5",
    }


async def test_an_unknown_material_says_how_to_find_one() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(404, json={"detail": "Material not found"}),
        "get_material",
        {"material_id": MATERIAL_ID},
    )

    assert result.is_error
    assert "search_materials" in result.content[0].text


async def test_a_learning_map_carries_reading_lists_and_citations() -> None:
    goal = {"id": "g1", "title": "Postgres", "status": "Active", "skills": [{}]}
    skill = {
        "key": "mvcc",
        "title": "MVCC",
        "materials": [
            {"material_id": MATERIAL_ID},
            {"title": "Isolation levels", "body": "## Snapshots\nText."},
        ],
        "questions": [
            {
                "kind": "Open",
                "prompt": "Explain the horizon.",
                "rubric": ["Long transactions"],
                "citation": {"material": 0, "section": "the-xmin-horizon"},
            }
        ],
    }

    result, requests = await _call(
        lambda r: httpx.Response(201, json=goal),
        "create_learning_map",
        {"title": "Postgres", "skills": [skill]},
    )

    assert not result.is_error
    sent = json.loads(requests[0].content)["skills"][0]
    assert sent["materials"] == skill["materials"]
    assert sent["questions"][0]["citation"] == {"material": 0, "section": "the-xmin-horizon"}


UPDATED_AT = "2026-12-05T09:00:00.123456Z"


async def test_update_material_sends_the_version_it_read_and_only_the_changes() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(200, json=_saved()),
        "update_material",
        {
            "material_id": MATERIAL_ID,
            "expected_updated_at": UPDATED_AT,
            "body": "## The xmin horizon\nVACUUM waits for the oldest snapshot.",
        },
    )

    assert not result.is_error
    assert result.structured_content["sections"] == ["the-xmin-horizon"]
    (request,) = requests
    assert request.method == "PATCH" and request.url.path == f"/api/v1/materials/{MATERIAL_ID}"
    assert json.loads(request.content) == {
        "expected_updated_at": UPDATED_AT,
        "body": "## The xmin horizon\nVACUUM waits for the oldest snapshot.",
    }


async def test_update_material_asks_to_reread_when_the_user_changed_it() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(409, json={"detail": "This material changed since you read it"}),
        "update_material",
        {"material_id": MATERIAL_ID, "expected_updated_at": UPDATED_AT, "title": "New"},
    )

    assert result.is_error
    assert "Call get_material again" in result.content[0].text


async def test_update_material_needs_a_change() -> None:
    result, requests = await _call(
        lambda r: httpx.Response(200, json=_saved()),
        "update_material",
        {"material_id": MATERIAL_ID, "expected_updated_at": UPDATED_AT},
    )

    assert result.is_error and requests == []
