"""The ticket tools ChatGPT sees (ADR 0007).

Read-only tools run without a prompt. The four writes are not marked
read-only, so ChatGPT asks the user before each one. There is no delete tool,
and the backend refuses a token on its delete route anyway.

The limits below mirror the backend's so ChatGPT learns them from the schema;
the backend still validates everything and is the authority.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from productivity_system_mcp.audit import ToolCallAudit, execute_audited_call
from productivity_system_mcp.backend_client import (
    BackendAuthError,
    BackendClient,
    BackendRejectedError,
    BackendUnavailableError,
)

# A list shows the start of each description; get_ticket shows all of it.
MAX_LISTED_DESCRIPTION_CHARS = 300
MAX_EVENTS_RETURNED = 50
MAX_ERRORS_REPORTED = 10

Status = Literal["Open", "Doing", "Done", "Failed"]
Priority = Literal["Low", "Medium", "High"]
ArchiveFilter = Literal["active", "archived", "all"]
# 30 minutes to 16 hours (ADR 0006).
EstimateMinutes = Literal[30, 60, 120, 240, 480, 960]
Title = Annotated[str, Field(min_length=1, max_length=200)]
# The app renders descriptions as GitHub-flavoured Markdown (ADR 0011).
Description = Annotated[
    str,
    Field(
        max_length=10_000, description="Markdown (GitHub flavoured); shown formatted in the app."
    ),
]

TICKET_INSTRUCTIONS = """\
Tickets are the user's own to-do items. Each has a status: Open -> Doing -> \
Done or Failed; Doing can go back to Open, and Done or Failed can only be \
reopened to Open. Priority is Low, Medium or High. estimate_minutes is one \
of 30, 60, 120, 240, 480 or 960 (half an hour to 16 hours) or empty. Tickets \
nest through parent_id. Dates are ISO 8601 with a UTC offset; ask the user \
for their time zone if you need one and do not know it.

Use list_tickets (with query to search titles) and get_ticket to look things \
up. A description can link a reading material as [words](material:<id>) or \
[words](material:<id>#<section>); doing so links the material to the ticket. \
Before create_ticket, update_ticket, change_ticket_status or \
set_ticket_archived, tell the user exactly what you are about to change and \
get their go-ahead. Tickets cannot be deleted from here; the user can \
archive one instead, or delete it in the web app.
"""


class Ticket(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    title: str
    description: str | None
    status: Status
    priority: Priority
    parent_id: str | None
    start_at: str
    due_at: str | None
    estimate_minutes: int | None
    resolved_at: str | None
    archived_at: str | None
    created_at: str
    updated_at: str


class ListedTicket(Ticket):
    is_description_truncated: bool = Field(
        default=False, description="True when description was cut; get_ticket has all of it."
    )


class TicketList(BaseModel):
    tickets: list[ListedTicket]
    total: int = Field(description="How many tickets match, across every page.")
    next_cursor: str | None = Field(description="Pass as cursor for the next page; null at end.")


class TicketEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    kind: str
    from_status: str | None
    to_status: str | None
    changes: dict[str, Any] | None
    created_at: str


class TicketMaterial(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    title: str
    read_state: str
    linked_from: Literal["ticket", "ancestor"]
    ancestor_title: str | None


class TicketDetail(BaseModel):
    ticket: Ticket
    history: list[TicketEvent] = Field(description="Most recent last.")
    is_history_truncated: bool
    materials: list[TicketMaterial] = Field(
        description=(
            "Reading materials linked to this ticket or to a parent of it. "
            "get_material reads one in full."
        )
    )


class NewTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: Description | None = None
    priority: Priority = "Medium"
    parent_id: uuid.UUID | None = Field(default=None, description="Nest under this ticket.")
    start_at: AwareDatetime | None = Field(default=None, description="Defaults to now.")
    due_at: AwareDatetime | None = None
    estimate_minutes: EstimateMinutes | None = None


class TicketChanges(BaseModel):
    """Only the fields given change. null clears description, parent_id
    (making the ticket a root), due_at and estimate_minutes."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    priority: Priority | None = None
    parent_id: uuid.UUID | None = None
    start_at: AwareDatetime | None = None
    due_at: AwareDatetime | None = None
    estimate_minutes: EstimateMinutes | None = None

    @model_validator(mode="after")
    def _check(self) -> TicketChanges:
        if not self.model_fields_set:
            raise ValueError("give at least one field to change")
        for field in ("title", "priority", "start_at"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be cleared")
        return self

    def get_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_unset=True)


def get_listed_ticket(item: dict[str, Any]) -> ListedTicket:
    ticket = ListedTicket.model_validate(item)
    description = ticket.description
    if description is not None and len(description) > MAX_LISTED_DESCRIPTION_CHARS:
        return ticket.model_copy(
            update={
                "description": description[:MAX_LISTED_DESCRIPTION_CHARS],
                "is_description_truncated": True,
            }
        )
    return ticket


def get_ticket_rejection_message(error: BackendRejectedError) -> str:
    detail = error.detail
    if error.status_code == 404:
        return "No such ticket. Use list_tickets to find the right id."
    if isinstance(detail, str):
        return f"productivity-system rejected the request: {detail}"
    if isinstance(detail, list):
        problems = []
        for item in detail[:MAX_ERRORS_REPORTED]:
            loc = [str(part) for part in item.get("loc", []) if part not in ("body", "query")]
            problems.append(f"{'.'.join(loc) or 'request'}: {item.get('msg', 'invalid')}")
        return "productivity-system rejected the request; nothing changed. " + "; ".join(problems)
    return f"productivity-system rejected the request ({error.status_code})."


def _get_tool_error(error: Exception, *, if_unavailable: str) -> ToolError:
    if isinstance(error, BackendUnavailableError):
        return ToolError(
            "productivity-system is unreachable right now (its server may be offline): "
            f"{error}. {if_unavailable}"
        )
    if isinstance(error, BackendAuthError):
        return ToolError(
            "productivity-system refused this connector's API token. The owner needs a token "
            "with the scopes this tool uses (tickets:read and tickets:write for tickets and "
            "sprints; learn:read, learn:write and learn:evaluate for learning maps; "
            "knowledge:read and knowledge:write for reading materials), set in "
            "Settings -> API tokens and in the MCP server's configuration."
        )
    if isinstance(error, BackendRejectedError):
        return ToolError(get_ticket_rejection_message(error))
    return ToolError("Unexpected error talking to productivity-system.")


RETRY_READ = "Try again later."
RETRY_WRITE = (
    "The change may or may not have been saved. Check with get_ticket before calling again."
)
# A ticket is not idempotent: two tickets with the same title are fine, so a
# blind retry could duplicate one (ADR 0007).
RETRY_CREATE = (
    "The ticket may or may not have been created. Before calling create_ticket again, call "
    "list_tickets with query set to its title so you do not create a duplicate."
)


async def execute_call[T](
    tool: str,
    if_unavailable: str,
    call: Callable[[ToolCallAudit], Awaitable[T]],
) -> T:
    with execute_audited_call(tool, str(uuid.uuid4())) as audit:
        try:
            return await call(audit)
        except ToolError:
            raise
        except Exception as exc:
            audit.error_kind = type(exc).__name__
            raise _get_tool_error(exc, if_unavailable=if_unavailable) from exc


def get_annotations(
    title: str, *, is_read_only: bool, is_destructive: bool = False, is_idempotent: bool = True
) -> ToolAnnotations:
    return ToolAnnotations(
        title=title,
        read_only_hint=is_read_only,
        destructive_hint=is_destructive,
        idempotent_hint=is_idempotent,
        open_world_hint=False,
    )


TicketId = Annotated[uuid.UUID, Field(description="The ticket's id, from list_tickets.")]


def create_ticket_tools(server: MCPServer, backend: BackendClient) -> None:
    """Register the ticket tools on ``server``."""

    @server.tool(
        name="list_tickets",
        title="List tickets",
        annotations=get_annotations("List tickets", is_read_only=True),
    )
    async def list_tickets(
        status: Status | None = None,
        priority: Priority | None = None,
        archived: ArchiveFilter = "active",
        query: Annotated[str | None, Field(max_length=200)] = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 25,
        cursor: str | None = None,
    ) -> TicketList:
        """The user's tickets, newest first, optionally filtered by status, priority,
        archive state and a text query matched against titles."""
        params: dict[str, Any] = {"archived": archived, "limit": limit}
        for key, value in (("status", status), ("priority", priority), ("cursor", cursor)):
            if value is not None:
                params[key] = value
        if query and query.strip():
            params["q"] = query.strip()

        async def call(audit: ToolCallAudit) -> TicketList:
            body = await backend.list_tickets(params, request_id=audit.trace_id)
            tickets = [get_listed_ticket(item) for item in body["items"]]
            audit.item_count = len(tickets)
            return TicketList(tickets=tickets, total=body["total"], next_cursor=body["next_cursor"])

        return await execute_call("list_tickets", RETRY_READ, call)

    @server.tool(
        name="get_ticket",
        title="Get a ticket",
        annotations=get_annotations("Get a ticket", is_read_only=True),
    )
    async def get_ticket(ticket_id: TicketId) -> TicketDetail:
        """One ticket in full, with its history of status changes and edits and
        the reading materials linked to it or to its parents."""

        async def call(audit: ToolCallAudit) -> TicketDetail:
            ticket = await backend.get_ticket(str(ticket_id), request_id=audit.trace_id)
            events = await backend.list_ticket_events(str(ticket_id), request_id=audit.trace_id)
            materials = await backend.list_ticket_materials(
                str(ticket_id), request_id=audit.trace_id
            )
            items = events["items"]
            audit.item_count = 1
            return TicketDetail(
                ticket=Ticket.model_validate(ticket),
                history=[TicketEvent.model_validate(e) for e in items[-MAX_EVENTS_RETURNED:]],
                is_history_truncated=len(items) > MAX_EVENTS_RETURNED,
                materials=[TicketMaterial.model_validate(m) for m in materials["items"]],
            )

        return await execute_call("get_ticket", RETRY_READ, call)

    @server.tool(
        name="get_ticket_stats",
        title="Get progress stats",
        annotations=get_annotations("Get progress stats", is_read_only=True),
    )
    async def get_ticket_stats(
        start: Annotated[AwareDatetime, Field(description="Period start, with UTC offset.")],
        end: Annotated[AwareDatetime, Field(description="Period end (exclusive), ≤ 93 days on.")],
    ) -> dict[str, Any]:
        """Progress over [start, end): tickets done and failed, estimated hours
        against the user's weekly capacity, the plan, overdue or stuck tickets,
        and the previous period of the same length for comparison."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            body: dict[str, Any] = await backend.get_ticket_stats(
                _get_iso(start), _get_iso(end), request_id=audit.trace_id
            )
            return body

        return await execute_call("get_ticket_stats", RETRY_READ, call)

    @server.tool(
        name="create_ticket",
        title="Create a ticket",
        annotations=get_annotations("Create a ticket", is_read_only=False, is_idempotent=False),
    )
    async def create_ticket(ticket: NewTicket) -> Ticket:
        """Create a ticket in Open status. Only call after the user agreed to it."""
        payload = ticket.model_dump(mode="json", exclude_none=True)

        async def call(audit: ToolCallAudit) -> Ticket:
            body = await backend.create_ticket(payload, request_id=audit.trace_id)
            audit.item_count = 1
            return Ticket.model_validate(body)

        return await execute_call("create_ticket", RETRY_CREATE, call)

    @server.tool(
        name="update_ticket",
        title="Edit a ticket",
        annotations=get_annotations("Edit a ticket", is_read_only=False, is_destructive=True),
    )
    async def update_ticket(ticket_id: TicketId, changes: TicketChanges) -> Ticket:
        """Change a ticket's fields; the ones not given stay as they are. Use
        change_ticket_status for status. Only call after the user agreed."""
        payload = changes.get_payload()

        async def call(audit: ToolCallAudit) -> Ticket:
            body = await backend.update_ticket(str(ticket_id), payload, request_id=audit.trace_id)
            audit.item_count = 1
            audit.extra["fields"] = sorted(payload)
            return Ticket.model_validate(body)

        return await execute_call("update_ticket", RETRY_WRITE, call)

    @server.tool(
        name="change_ticket_status",
        title="Change a ticket's status",
        annotations=get_annotations(
            "Change a ticket's status", is_read_only=False, is_idempotent=False
        ),
    )
    async def change_ticket_status(ticket_id: TicketId, status: Status) -> Ticket:
        """Move a ticket along its lifecycle: Open -> Doing -> Done or Failed;
        Doing -> Open; Done or Failed -> Open (reopen). Only call after the user
        agreed."""

        async def call(audit: ToolCallAudit) -> Ticket:
            body = await backend.update_ticket_status(
                str(ticket_id), status, request_id=audit.trace_id
            )
            audit.item_count = 1
            audit.extra["to_status"] = status
            return Ticket.model_validate(body)

        return await execute_call("change_ticket_status", RETRY_WRITE, call)

    @server.tool(
        name="set_ticket_archived",
        title="Archive or unarchive a ticket",
        annotations=get_annotations("Archive or unarchive a ticket", is_read_only=False),
    )
    async def set_ticket_archived(
        ticket_id: TicketId,
        is_archived: Annotated[bool, Field(description="true archives, false unarchives.")],
    ) -> Ticket:
        """Archive a ticket to hide it from the board, or bring it back. Only call
        after the user agreed."""

        async def call(audit: ToolCallAudit) -> Ticket:
            body = await backend.update_ticket_archived(
                str(ticket_id), is_archived, request_id=audit.trace_id
            )
            audit.item_count = 1
            audit.extra["is_archived"] = is_archived
            return Ticket.model_validate(body)

        return await execute_call("set_ticket_archived", RETRY_WRITE, call)


def _get_iso(value: datetime) -> str:
    return value.isoformat()
