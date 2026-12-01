"""Tool behaviour against a mocked backend, in process: no network."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from mcp import Client

from productivity_system_mcp.audit import AUDIT_LOGGER
from productivity_system_mcp.tools import MAX_TAGS_RETURNED, create_server, get_idempotency_key
from tests.conftest import TOKEN, build_settings

Handler = Callable[[httpx.Request], httpx.Response]


class FakeBackend:
    def __init__(self, handler: Handler) -> None:
        self.requests: list[httpx.Request] = []
        self._handler = handler

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._handler(request)


def _batch_ok(request: httpx.Request, *, is_replay: bool = False) -> httpx.Response:
    cards = json.loads(request.content)["cards"]
    items = [
        {"id": f"id-{i}", "front": c["front"], "tags": [t.lower() for t in c.get("tags", [])]}
        for i, c in enumerate(cards)
    ]
    return httpx.Response(200 if is_replay else 201, json={"items": items, "is_replay": is_replay})


async def _call(handler: Handler, tool: str, args: dict[str, Any] | None = None) -> Any:
    backend = FakeBackend(handler)
    server = create_server(build_settings(), transport=httpx.MockTransport(backend))
    async with Client(server) as client:
        result = await client.call_tool(tool, args or {})
    return result, backend


CARDS = [
    {"front": "Capital of France?", "back": "Paris", "tags": ["Geography"]},
    {"front": "2 + 2", "back": "4", "max_iterations": 3},
]


async def test_flashcard_tools_have_honest_hints() -> None:
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    create, tags = tools["create_flashcards"], tools["list_flashcard_tags"]
    assert create.annotations is not None and create.annotations.read_only_hint is False
    assert create.annotations.destructive_hint is False
    assert tags.annotations is not None and tags.annotations.read_only_hint is True


async def test_create_sends_cards_with_token_and_idempotency_key() -> None:
    result, backend = await _call(_batch_ok, "create_flashcards", {"cards": CARDS})

    assert result.is_error is False
    assert result.structured_content["created_count"] == 2
    assert result.structured_content["is_replay"] is False
    assert [c["front"] for c in result.structured_content["cards"]] == [
        "Capital of France?",
        "2 + 2",
    ]

    [request] = backend.requests
    assert request.method == "POST"
    assert request.url.path == "/api/v1/flashcards/batch"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert request.headers["x-request-id"]
    sent = json.loads(request.content)["cards"]
    assert sent[0] == {"front": "Capital of France?", "back": "Paris", "tags": ["Geography"]}
    assert "max_iterations" not in sent[0]
    assert request.headers["idempotency-key"] == get_idempotency_key(sent)


async def test_replay_reports_nothing_new() -> None:
    result, _ = await _call(
        lambda r: _batch_ok(r, is_replay=True), "create_flashcards", {"cards": CARDS}
    )
    assert result.is_error is False
    assert result.structured_content["is_replay"] is True
    assert result.structured_content["created_count"] == 0


async def test_too_many_cards_never_reach_the_backend() -> None:
    cards = [{"front": f"q{i}", "back": "a"} for i in range(51)]
    result, backend = await _call(_batch_ok, "create_flashcards", {"cards": cards})
    assert result.is_error is True
    assert backend.requests == []


async def test_invalid_card_never_reaches_the_backend() -> None:
    result, backend = await _call(
        _batch_ok, "create_flashcards", {"cards": [{"front": "", "back": "a"}]}
    )
    assert result.is_error is True
    assert backend.requests == []


async def test_backend_validation_error_names_the_card() -> None:
    detail = [
        {"loc": ["body", "cards", 1, "front"], "msg": "String should have at most 500 characters"}
    ]
    result, _ = await _call(
        lambda r: httpx.Response(422, json={"detail": detail}),
        "create_flashcards",
        {"cards": CARDS},
    )
    assert result.is_error is True
    text = result.content[0].text
    assert "card 2 front" in text
    assert "nothing was created" in text


@pytest.mark.parametrize("status", [401, 403])
async def test_refused_token_says_how_to_fix_it(status: int) -> None:
    result, _ = await _call(
        lambda r: httpx.Response(status, json={"detail": "x"}),
        "create_flashcards",
        {"cards": CARDS},
    )
    assert result.is_error is True
    assert "API token" in result.content[0].text
    assert TOKEN not in result.content[0].text


async def test_offline_backend_is_reported_as_safe_to_retry() -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    result, _ = await _call(offline, "create_flashcards", {"cards": CARDS})
    assert result.is_error is True
    assert "unreachable" in result.content[0].text
    assert "will not create duplicates" in result.content[0].text


async def test_backend_5xx_is_unavailable() -> None:
    result, _ = await _call(lambda r: httpx.Response(503), "create_flashcards", {"cards": CARDS})
    assert result.is_error is True
    assert "unreachable" in result.content[0].text


async def test_list_tags() -> None:
    result, backend = await _call(
        lambda r: httpx.Response(200, json={"tags": ["go", "python"]}), "list_flashcard_tags"
    )
    assert result.structured_content == {"tags": ["go", "python"], "is_truncated": False}
    assert backend.requests[0].url.path == "/api/v1/flashcards/tags"
    assert backend.requests[0].headers["authorization"] == f"Bearer {TOKEN}"


async def test_list_tags_is_capped() -> None:
    tags = [f"t{i:04d}" for i in range(MAX_TAGS_RETURNED + 5)]
    result, _ = await _call(
        lambda r: httpx.Response(200, json={"tags": tags}), "list_flashcard_tags"
    )
    assert len(result.structured_content["tags"]) == MAX_TAGS_RETURNED
    assert result.structured_content["is_truncated"] is True


async def test_audit_logs_counts_never_contents(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=AUDIT_LOGGER)
    secret_text = "very-private-card-text"
    await _call(
        _batch_ok,
        "create_flashcards",
        {"cards": [{"front": secret_text, "back": secret_text, "tags": ["privatetag"]}]},
    )
    await _call(lambda r: httpx.Response(503), "create_flashcards", {"cards": CARDS})

    records = [r for r in caplog.records if r.name == AUDIT_LOGGER]
    assert [(r.tool, r.outcome, r.item_count) for r in records] == [  # type: ignore[attr-defined]
        ("create_flashcards", "ok", 1),
        ("create_flashcards", "error", 2),
    ]
    assert records[1].error_kind == "BackendUnavailableError"  # type: ignore[attr-defined]
    assert all(r.latency_ms >= 0 and r.trace_id for r in records)  # type: ignore[attr-defined]
    logged = " ".join(str(vars(r)) for r in caplog.records)
    for leaked in (secret_text, "privatetag", TOKEN):
        assert leaked not in logged


async def test_create_flashcards_says_the_back_is_markdown() -> None:
    # The review page renders the back as Markdown (ADR 0011).
    server = create_server(
        build_settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert "Markdown" in json.dumps(tools["create_flashcards"].input_schema)
