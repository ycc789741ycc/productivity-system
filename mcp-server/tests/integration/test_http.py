"""The real HTTP surface: uvicorn serving the app tunnel-client calls, and a
stand-in backend on its own port. Both sides speak over loopback sockets."""

import asyncio
import json
import socket
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import uvicorn
from mcp import Client
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from productivity_system_mcp.http_app import create_app
from tests.conftest import TOKEN, build_settings


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


async def _serve(app: Any, port: int) -> tuple[uvicorn.Server, asyncio.Task[None]]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    # uvicorn exposes no startup event to await; poll its flag, bounded.
    for _ in range(500):
        if server.started:
            break
        await asyncio.sleep(0.01)  # noqa: ASYNC110
    else:
        raise RuntimeError("uvicorn did not start")
    return server, task


def _ticket(title: str) -> dict[str, Any]:
    return {
        "id": "3f2b8f0e-5d0c-4a52-9a8e-2c4f1b7a9d10",
        "title": title,
        "description": None,
        "status": "Open",
        "priority": "Medium",
        "parent_id": None,
        "start_at": "2026-11-20T09:00:00Z",
        "due_at": None,
        "estimate_minutes": None,
        "resolved_at": None,
        "archived_at": None,
        "created_at": "2026-11-20T09:00:00Z",
        "updated_at": "2026-11-20T09:00:00Z",
    }


class StandInBackend:
    """Answers the backend routes the MCP server calls, and records them."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.app = Starlette(
            routes=[
                Route("/api/v1/flashcards/batch", self.batch, methods=["POST"]),
                Route("/api/v1/flashcards/tags", self.tags, methods=["GET"]),
                Route("/api/v1/tickets", self.tickets, methods=["GET", "POST"]),
            ]
        )

    async def batch(self, request: Request) -> JSONResponse:
        body = await request.json()
        self.calls.append(
            {"path": request.url.path, "headers": dict(request.headers), "body": body}
        )
        if request.headers.get("authorization") != f"Bearer {TOKEN}":
            return JSONResponse({"detail": "Invalid or revoked API token"}, status_code=401)
        items = [
            {"id": f"id-{i}", "front": c["front"], "tags": c.get("tags", [])}
            for i, c in enumerate(body["cards"])
        ]
        return JSONResponse({"items": items, "is_replay": False}, status_code=201)

    async def tickets(self, request: Request) -> JSONResponse:
        body = await request.json() if request.method == "POST" else None
        self.calls.append(
            {
                "path": request.url.path,
                "method": request.method,
                "params": dict(request.query_params),
                "body": body,
            }
        )
        if body is not None:
            return JSONResponse(_ticket(body["title"]), status_code=201)
        return JSONResponse({"items": [_ticket("Existing")], "next_cursor": None, "total": 1})

    async def tags(self, request: Request) -> JSONResponse:
        self.calls.append({"path": request.url.path, "headers": dict(request.headers)})
        return JSONResponse({"tags": ["geography"]})


@pytest.fixture
async def stack() -> AsyncIterator[tuple[str, StandInBackend]]:
    backend = StandInBackend()
    backend_port, mcp_port = _free_port(), _free_port()
    settings = build_settings(
        backend_url=f"http://127.0.0.1:{backend_port}",
        mcp_allowed_hosts=f"127.0.0.1:{mcp_port}",
    )
    servers = [
        await _serve(backend.app, backend_port),
        await _serve(create_app(settings), mcp_port),
    ]
    try:
        yield f"http://127.0.0.1:{mcp_port}", backend
    finally:
        for server, task in servers:
            server.should_exit = True
            await task


async def test_tools_over_streamable_http(stack: tuple[str, StandInBackend]) -> None:
    base, backend = stack
    async with Client(f"{base}/mcp") as client:
        names = {t.name for t in (await client.list_tools()).tools}
        tags = await client.call_tool("list_flashcard_tags", {})
        created = await client.call_tool(
            "create_flashcards", {"cards": [{"front": "Capital of France?", "back": "Paris"}]}
        )

    assert names == {
        "create_flashcards",
        "list_flashcard_tags",
        "list_tickets",
        "get_ticket",
        "get_ticket_stats",
        "create_ticket",
        "update_ticket",
        "change_ticket_status",
        "set_ticket_archived",
        "get_sprint_planning",
        "propose_sprint_plan",
        "list_learning_goals",
        "get_learning_goal",
        "create_learning_map",
        "revise_learning_map",
        "replace_skill_questions",
        "list_pending_evaluations",
        "submit_evaluation",
        "search_materials",
        "get_material",
        "save_material",
        "update_material",
    }
    assert tags.structured_content == {"tags": ["geography"], "is_truncated": False}
    assert created.is_error is False
    assert created.structured_content["created_count"] == 1

    batch_call = next(c for c in backend.calls if c["path"].endswith("/batch"))
    assert batch_call["headers"]["authorization"] == f"Bearer {TOKEN}"
    assert batch_call["headers"]["idempotency-key"].startswith("chatgpt-")
    assert batch_call["body"] == {
        "cards": [{"front": "Capital of France?", "back": "Paris", "tags": []}]
    }


async def test_ticket_tools_over_streamable_http(stack: tuple[str, StandInBackend]) -> None:
    base, backend = stack
    async with Client(f"{base}/mcp") as client:
        listed = await client.call_tool("list_tickets", {"query": "Existing"})
        created = await client.call_tool("create_ticket", {"ticket": {"title": "New one"}})

    assert listed.is_error is False
    assert [t["title"] for t in listed.structured_content["tickets"]] == ["Existing"]
    assert created.is_error is False
    assert created.structured_content["title"] == "New one"

    list_call, create_call = backend.calls
    assert list_call["params"] == {"q": "Existing", "archived": "active", "limit": "25"}
    assert create_call["method"] == "POST"
    assert create_call["body"] == {"title": "New one", "priority": "Medium"}


async def test_health(stack: tuple[str, StandInBackend]) -> None:
    base, _ = stack
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{base}/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_unknown_host_header_is_refused(stack: tuple[str, StandInBackend]) -> None:
    base, backend = stack
    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {},
    }
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base}/mcp",
            content=json.dumps(initialize),
            headers={
                "Host": "attacker.example",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
    assert response.status_code in (400, 403, 421)
    assert backend.calls == []
