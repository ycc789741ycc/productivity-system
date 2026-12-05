"""Ticket tools against a mocked backend, in process: no network (ADR 0007)."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from mcp import Client

from productivity_system_mcp.audit import AUDIT_LOGGER
from productivity_system_mcp.ticket_tools import MAX_EVENTS_RETURNED, MAX_LISTED_DESCRIPTION_CHARS
from productivity_system_mcp.tools import create_server
from tests.conftest import TOKEN, build_settings

Handler = Callable[[httpx.Request], httpx.Response]

TICKET_ID = "3f2b8f0e-5d0c-4a52-9a8e-2c4f1b7a9d10"
TICKETS = "/api/v1/tickets"

READ_TOOLS = {"list_tickets", "get_ticket", "get_ticket_stats"}
WRITE_TOOLS = {"create_ticket", "update_ticket", "change_ticket_status", "set_ticket_archived"}


def _ticket(**overrides: Any) -> dict[str, Any]:
    return {
        "id": TICKET_ID,
        "title": "Write the report",
        "description": "Quarterly numbers",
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
        **overrides,
    }


class FakeBackend:
    def __init__(self, handler: Handler) -> None:
        self.requests: list[httpx.Request] = []
        self._handler = handler

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._handler(request)


async def _call(handler: Handler, tool: str, args: dict[str, Any] | None = None) -> Any:
    backend = FakeBackend(handler)
    server = create_server(build_settings(), transport=httpx.MockTransport(backend))
    async with Client(server) as client:
        result = await client.call_tool(tool, args or {})
    return result, backend


def _sent(request: httpx.Request) -> Any:
    return json.loads(request.content)


async def test_tool_set_has_no_delete_and_honest_hints() -> None:
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    sprint_tools = {"get_sprint_planning", "propose_sprint_plan"}
    learning_tools = {
        "list_learning_goals",
        "get_learning_goal",
        "create_learning_map",
        "revise_learning_map",
        "replace_skill_questions",
        "list_pending_evaluations",
        "submit_evaluation",
    }
    knowledge_tools = {"search_materials", "get_material", "save_material", "update_material"}
    assert set(tools) == (
        {"create_flashcards", "list_flashcard_tags"}
        | READ_TOOLS
        | WRITE_TOOLS
        | sprint_tools
        | learning_tools
        | knowledge_tools
    )
    assert not any("delete" in name for name in tools)
    for name in READ_TOOLS:
        annotations = tools[name].annotations
        assert annotations is not None and annotations.read_only_hint is True
    for name in WRITE_TOOLS:
        annotations = tools[name].annotations
        assert annotations is not None and annotations.read_only_hint is False
    update = tools["update_ticket"].annotations
    assert update is not None and update.destructive_hint is True
    create = tools["create_ticket"].annotations
    assert create is not None and create.idempotent_hint is False


async def test_list_tickets_forwards_filters_and_cuts_long_descriptions() -> None:
    long = "x" * (MAX_LISTED_DESCRIPTION_CHARS + 50)
    body = {
        "items": [_ticket(description=long), _ticket(id="other", description=None)],
        "next_cursor": "c2",
        "total": 7,
    }
    result, backend = await _call(
        lambda r: httpx.Response(200, json=body),
        "list_tickets",
        {"status": "Doing", "query": "  report ", "limit": 2},
    )

    assert result.is_error is False
    out = result.structured_content
    assert out["total"] == 7
    assert out["next_cursor"] == "c2"
    first, second = out["tickets"]
    assert len(first["description"]) == MAX_LISTED_DESCRIPTION_CHARS
    assert first["is_description_truncated"] is True
    assert second["is_description_truncated"] is False

    [request] = backend.requests
    assert request.method == "GET"
    assert request.url.path == TICKETS
    assert dict(request.url.params) == {
        "status": "Doing",
        "q": "report",
        "limit": "2",
        "archived": "active",
    }
    assert request.headers["authorization"] == f"Bearer {TOKEN}"


async def test_list_tickets_rejects_bad_filters_before_the_backend() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200), "list_tickets", {"status": "Blocked"}
    )
    assert result.is_error is True
    assert backend.requests == []


async def test_get_ticket_joins_ticket_and_recent_history() -> None:
    events = [
        {
            "id": f"e{i}",
            "kind": "updated",
            "from_status": None,
            "to_status": None,
            "changes": {"title": {"from": "a", "to": "b"}},
            "created_at": "2026-11-20T10:00:00Z",
        }
        for i in range(MAX_EVENTS_RETURNED + 3)
    ]

    materials = [
        {
            "id": "m1",
            "title": "MVCC and vacuum",
            "origin": "ChatGPT",
            "tags": [],
            "read_state": "unread",
            "linked_from": "ancestor",
            "ancestor_ticket_id": "p1",
            "ancestor_title": "Performance pass",
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/events"):
            return httpx.Response(200, json={"items": events})
        if request.url.path.endswith("/materials"):
            return httpx.Response(200, json={"items": materials})
        return httpx.Response(200, json=_ticket())

    result, backend = await _call(handler, "get_ticket", {"ticket_id": TICKET_ID})

    assert result.is_error is False
    out = result.structured_content
    assert out["ticket"]["title"] == "Write the report"
    assert len(out["history"]) == MAX_EVENTS_RETURNED
    assert out["is_history_truncated"] is True
    assert out["materials"] == [
        {
            "id": "m1",
            "title": "MVCC and vacuum",
            "read_state": "unread",
            "linked_from": "ancestor",
            "ancestor_title": "Performance pass",
        }
    ]
    assert [r.url.path for r in backend.requests] == [
        f"{TICKETS}/{TICKET_ID}",
        f"{TICKETS}/{TICKET_ID}/events",
        f"{TICKETS}/{TICKET_ID}/materials",
    ]


async def test_unknown_ticket_points_to_list_tickets() -> None:
    result, _ = await _call(
        lambda r: httpx.Response(404, json={"detail": "Ticket not found"}),
        "get_ticket",
        {"ticket_id": TICKET_ID},
    )
    assert result.is_error is True
    assert "list_tickets" in result.content[0].text


async def test_malformed_ticket_id_never_reaches_the_backend() -> None:
    result, backend = await _call(lambda r: httpx.Response(200), "get_ticket", {"ticket_id": "1"})
    assert result.is_error is True
    assert backend.requests == []


async def test_stats_forwards_the_period_with_offsets() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json={"current": {"done_count": 3}}),
        "get_ticket_stats",
        {"start": "2026-11-16T00:00:00+09:00", "end": "2026-11-23T00:00:00+09:00"},
    )
    assert result.is_error is False
    assert result.structured_content == {"current": {"done_count": 3}}
    [request] = backend.requests
    assert request.url.path == f"{TICKETS}/stats"
    assert dict(request.url.params) == {
        "start": "2026-11-16T00:00:00+09:00",
        "end": "2026-11-23T00:00:00+09:00",
    }


async def test_stats_needs_an_offset() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json={}),
        "get_ticket_stats",
        {"start": "2026-11-16T00:00:00", "end": "2026-11-23T00:00:00"},
    )
    assert result.is_error is True
    assert backend.requests == []


async def test_create_ticket_sends_only_given_fields() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(201, json=_ticket(priority="High", estimate_minutes=120)),
        "create_ticket",
        {"ticket": {"title": "Write the report", "priority": "High", "estimate_minutes": 120}},
    )
    assert result.is_error is False
    assert result.structured_content["priority"] == "High"
    [request] = backend.requests
    assert request.method == "POST"
    assert request.url.path == TICKETS
    assert _sent(request) == {
        "title": "Write the report",
        "priority": "High",
        "estimate_minutes": 120,
    }


async def test_create_ticket_rejects_an_off_scale_estimate() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(201, json=_ticket()),
        "create_ticket",
        {"ticket": {"title": "x", "estimate_minutes": 45}},
    )
    assert result.is_error is True
    assert backend.requests == []


async def test_create_ticket_offline_warns_against_a_blind_retry() -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    result, _ = await _call(offline, "create_ticket", {"ticket": {"title": "x"}})
    assert result.is_error is True
    text = result.content[0].text
    assert "unreachable" in text
    assert "list_tickets" in text


async def test_update_ticket_sends_only_changed_fields_and_explicit_clears() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json=_ticket(title="New")),
        "update_ticket",
        {"ticket_id": TICKET_ID, "changes": {"title": "New", "due_at": None, "parent_id": None}},
    )
    assert result.is_error is False
    [request] = backend.requests
    assert request.method == "PATCH"
    assert request.url.path == f"{TICKETS}/{TICKET_ID}"
    assert _sent(request) == {"title": "New", "due_at": None, "parent_id": None}


@pytest.mark.parametrize(
    "changes", [{}, {"title": None}, {"priority": None}, {"start_at": None}, {"status": "Done"}]
)
async def test_update_ticket_refuses_empty_or_impossible_changes(changes: dict[str, Any]) -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json=_ticket()),
        "update_ticket",
        {"ticket_id": TICKET_ID, "changes": changes},
    )
    assert result.is_error is True
    assert backend.requests == []


async def test_change_status_reports_an_invalid_transition() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(422, json={"detail": "Cannot transition from Open to Done"}),
        "change_ticket_status",
        {"ticket_id": TICKET_ID, "status": "Done"},
    )
    assert result.is_error is True
    assert "Cannot transition from Open to Done" in result.content[0].text
    [request] = backend.requests
    assert request.method == "PUT"
    assert request.url.path == f"{TICKETS}/{TICKET_ID}/status"
    assert _sent(request) == {"status": "Done"}


async def test_set_archived_maps_to_the_backend_field() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json=_ticket(archived_at="2026-11-21T00:00:00Z")),
        "set_ticket_archived",
        {"ticket_id": TICKET_ID, "is_archived": True},
    )
    assert result.is_error is False
    assert result.structured_content["archived_at"] == "2026-11-21T00:00:00Z"
    [request] = backend.requests
    assert request.url.path == f"{TICKETS}/{TICKET_ID}/archive"
    assert _sent(request) == {"archived": True}


async def test_validation_errors_name_the_field() -> None:
    detail = [{"loc": ["body", "due_at"], "msg": "due_at must be after start_at"}]
    result, _ = await _call(
        lambda r: httpx.Response(422, json={"detail": detail}),
        "update_ticket",
        {"ticket_id": TICKET_ID, "changes": {"due_at": "2020-01-01T00:00:00Z"}},
    )
    assert result.is_error is True
    assert "due_at: due_at must be after start_at" in result.content[0].text


@pytest.mark.parametrize("status", [401, 403])
async def test_refused_token_names_the_scopes(status: int) -> None:
    result, _ = await _call(lambda r: httpx.Response(status, json={"detail": "x"}), "list_tickets")
    assert result.is_error is True
    text = result.content[0].text
    assert "tickets:read" in text
    assert TOKEN not in text


async def test_audit_logs_never_carry_ticket_text(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=AUDIT_LOGGER)
    secret = "very-private-ticket-title"
    await _call(
        lambda r: httpx.Response(201, json=_ticket(title=secret, description=secret)),
        "create_ticket",
        {"ticket": {"title": secret, "description": secret}},
    )
    await _call(
        lambda r: httpx.Response(200, json=_ticket(title=secret)),
        "update_ticket",
        {"ticket_id": TICKET_ID, "changes": {"title": secret}},
    )
    await _call(lambda r: httpx.Response(503), "list_tickets", {"query": secret})

    records = [r for r in caplog.records if r.name == AUDIT_LOGGER]
    assert [(r.tool, r.outcome) for r in records] == [  # type: ignore[attr-defined]
        ("create_ticket", "ok"),
        ("update_ticket", "ok"),
        ("list_tickets", "error"),
    ]
    assert records[1].fields == ["title"]  # type: ignore[attr-defined]
    logged = " ".join(str(vars(r)) for r in caplog.records)
    for leaked in (secret, TOKEN):
        assert leaked not in logged


async def test_ticket_write_tools_say_descriptions_are_markdown() -> None:
    # The app renders descriptions as Markdown (ADR 0011); ChatGPT learns it from the schema.
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    for name in ("create_ticket", "update_ticket"):
        assert "Markdown" in json.dumps(tools[name].input_schema)
