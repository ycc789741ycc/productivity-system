"""The server ChatGPT sees: two flashcard tools here, the ticket tools in
``ticket_tools`` (ADR 0007), the sprint tools in ``sprint_tools`` (ADR 0008),
the learning-map tools in ``learning_tools`` (ADR 0009) and the
reading-material tools in ``knowledge_tools`` (ADR 0012). Nothing else.

- ``create_flashcards``: a write. ChatGPT asks the user to confirm before
  calling it, because it is not marked read-only.
- ``list_flashcard_tags``: read-only, so it runs without a prompt.

The limits below mirror the backend's so ChatGPT learns them from the schema;
the backend still validates everything and is the authority.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Annotated, Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from productivity_system_mcp.audit import execute_audited_call
from productivity_system_mcp.backend_client import (
    BackendAuthError,
    BackendClient,
    BackendRejectedError,
    BackendUnavailableError,
)
from productivity_system_mcp.config import Settings
from productivity_system_mcp.knowledge_tools import KNOWLEDGE_INSTRUCTIONS, create_knowledge_tools
from productivity_system_mcp.learning_tools import LEARNING_INSTRUCTIONS, create_learning_tools
from productivity_system_mcp.sprint_tools import SPRINT_INSTRUCTIONS, create_sprint_tools
from productivity_system_mcp.ticket_tools import TICKET_INSTRUCTIONS, create_ticket_tools

MAX_CARDS_PER_CALL = 50
MAX_TAGS_RETURNED = 500
MAX_ERRORS_REPORTED = 10
IDEMPOTENCY_KEY_MARKER = "chatgpt-"

FLASHCARD_INSTRUCTIONS = """\
Flashcards: before calling create_flashcards, show the user every card you intend to \
export (front, back, tags) and get their go-ahead. Call list_flashcard_tags \
first and reuse an existing tag when one fits, instead of inventing a near \
duplicate. Keep each front a short question or prompt and put the answer on \
the back. Exporting the exact same cards again is safe: it creates nothing \
new and reports the cards from the first export.
"""

INSTRUCTIONS = (
    "Works with the user's productivity-system account: their tickets, "
    "their reading materials, their learning maps and their flashcards.\n\n"
    + TICKET_INSTRUCTIONS
    + "\n"
    + SPRINT_INSTRUCTIONS
    + "\n"
    + KNOWLEDGE_INSTRUCTIONS
    + "\n"
    + LEARNING_INSTRUCTIONS
    + "\n"
    + FLASHCARD_INSTRUCTIONS
)


class CardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    front: str = Field(
        min_length=1,
        max_length=500,
        description="The prompt or question side of the card. Inline Markdown is shown formatted.",
    )
    back: str = Field(
        min_length=1,
        max_length=10_000,
        description="The answer side of the card, in Markdown (GitHub flavoured; no headers).",
    )
    tags: list[Annotated[str, Field(min_length=1, max_length=50)]] = Field(
        default_factory=list,
        max_length=20,
        description="Topic tags. Lowercased by the server. Prefer existing tags.",
    )
    max_iterations: int | None = Field(
        default=None,
        ge=1,
        le=100,
        description="Correct reviews in a row before the card retires. Omit for the default (5).",
    )


class ExportedCard(BaseModel):
    id: str
    front: str
    tags: list[str]


class ExportResult(BaseModel):
    created_count: int = Field(description="Cards created by this call; 0 when is_replay.")
    is_replay: bool = Field(
        description="True when these exact cards were exported before and nothing new was made."
    )
    cards: list[ExportedCard]


class TagList(BaseModel):
    tags: list[str]
    is_truncated: bool


def get_idempotency_key(cards: list[dict[str, Any]]) -> str:
    """The same cards always map to the same key, so a retry (by ChatGPT or
    by the tunnel) replays the first export instead of duplicating it."""
    canonical = json.dumps(cards, sort_keys=True, ensure_ascii=False)
    return IDEMPOTENCY_KEY_MARKER + hashlib.sha256(canonical.encode()).hexdigest()


def get_rejection_message(error: BackendRejectedError) -> str:
    detail = error.detail
    if isinstance(detail, str):
        return f"productivity-system rejected the request: {detail}"
    if isinstance(detail, list):
        problems = []
        for item in detail[:MAX_ERRORS_REPORTED]:
            loc = [part for part in item.get("loc", []) if part not in ("body",)]
            where = _get_location(loc)
            problems.append(f"{where}: {item.get('msg', 'invalid')}")
        return "productivity-system rejected the cards; nothing was created. " + "; ".join(problems)
    return f"productivity-system rejected the request ({error.status_code})."


def _get_location(loc: list[Any]) -> str:
    if len(loc) >= 2 and loc[0] == "cards" and isinstance(loc[1], int):
        field = ".".join(str(p) for p in loc[2:]) or "card"
        return f"card {loc[1] + 1} {field}"
    return ".".join(str(p) for p in loc) or "request"


def _get_tool_error(error: Exception) -> ToolError:
    if isinstance(error, BackendUnavailableError):
        return ToolError(
            "productivity-system is unreachable right now (its server may be offline): "
            f"{error}. The cards may or may not have been saved; calling again with the "
            "same cards is safe and will not create duplicates."
        )
    if isinstance(error, BackendAuthError):
        return ToolError(
            "productivity-system refused this connector's API token. The owner needs to "
            "create a new token in Settings -> API tokens and update the MCP server's "
            "configuration."
        )
    if isinstance(error, BackendRejectedError):
        return ToolError(get_rejection_message(error))
    return ToolError("Unexpected error talking to productivity-system.")


def create_server(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> MCPServer:
    backend = BackendClient(settings, transport=transport)
    server = MCPServer(
        name="productivity-system",
        title="productivity-system",
        instructions=INSTRUCTIONS,
        version="0.2.0",
    )

    @server.tool(
        name="create_flashcards",
        title="Export flashcards to productivity-system",
        annotations=ToolAnnotations(
            title="Export flashcards to productivity-system",
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def create_flashcards(
        cards: Annotated[list[CardInput], Field(min_length=1, max_length=MAX_CARDS_PER_CALL)],
    ) -> ExportResult:
        """Save flashcards to the user's productivity-system account, all or none.

        Only call after the user has seen the cards and agreed to export them.
        """
        payload = [card.model_dump(exclude_none=True) for card in cards]
        with execute_audited_call("create_flashcards", str(uuid.uuid4())) as audit:
            audit.item_count = len(payload)
            try:
                result = await backend.create_flashcards(
                    payload,
                    idempotency_key=get_idempotency_key(payload),
                    request_id=audit.trace_id,
                )
            except Exception as exc:
                audit.error_kind = type(exc).__name__
                raise _get_tool_error(exc) from exc
            audit.extra["is_replay"] = result.is_replay
        return ExportResult(
            created_count=0 if result.is_replay else len(result.cards),
            is_replay=result.is_replay,
            cards=[ExportedCard(id=c.id, front=c.front, tags=c.tags) for c in result.cards],
        )

    @server.tool(
        name="list_flashcard_tags",
        title="List flashcard tags",
        annotations=ToolAnnotations(
            title="List flashcard tags",
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def list_flashcard_tags() -> TagList:
        """The tags already used on the user's flashcards, alphabetically."""
        with execute_audited_call("list_flashcard_tags", str(uuid.uuid4())) as audit:
            try:
                tags = await backend.get_tags(request_id=audit.trace_id)
            except Exception as exc:
                audit.error_kind = type(exc).__name__
                raise _get_tool_error(exc) from exc
            audit.extra["tag_count"] = len(tags)
        return TagList(tags=tags[:MAX_TAGS_RETURNED], is_truncated=len(tags) > MAX_TAGS_RETURNED)

    create_ticket_tools(server, backend)
    create_sprint_tools(server, backend)
    create_learning_tools(server, backend)
    create_knowledge_tools(server, backend)

    # The SDK leaves custom_route unannotated.
    @server.custom_route("/health", methods=["GET"], include_in_schema=False)  # type: ignore[untyped-decorator]
    async def health(_request: Request) -> Response:
        return JSONResponse({"status": "ok"})

    return server
