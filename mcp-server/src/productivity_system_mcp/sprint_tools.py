"""The sprint planning tools ChatGPT sees (ADR 0008).

``get_sprint_planning`` reads everything a plan needs in one call.
``propose_sprint_plan`` stores a suggestion the user reviews and applies in
the web app; it changes no ticket and no sprint by itself, and nothing here
can apply it: the backend's apply route is cookie-only.

ChatGPT brings its own view of the user's week (calendar, email, other
tools) through its own connectors. Only the hours adjustment and the
reasons it writes reach this server; no calendar or mail data is stored.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from productivity_system_mcp.audit import ToolCallAudit
from productivity_system_mcp.backend_client import BackendClient
from productivity_system_mcp.ticket_tools import (
    MAX_LISTED_DESCRIPTION_CHARS,
    RETRY_READ,
    Description,
    EstimateMinutes,
    Priority,
    TicketId,
    Title,
    execute_call,
    get_annotations,
)

MAX_ENTRIES = 100
MAX_ADJUSTMENT_MINUTES = 6000
Reason = Annotated[str, Field(min_length=1, max_length=120)]
SprintId = Annotated[
    uuid.UUID, Field(description="The planned or active sprint's id, from get_sprint_planning.")
]

SPRINT_INSTRUCTIONS = """\
Sprints: the user works in sprints (one week unless they changed it). \
Tickets wait in a ranked backlog until pulled into a sprint, and unfinished \
ones move into the next sprint by themselves. Call get_sprint_planning for \
the active and planned sprint, the backlog, past sprints and the forecast \
(estimated hours the user usually finishes per sprint).

Only adjust capacity or plan a sprint when the user asks. When they do, you \
may look at their calendar, email or other tools if they let you, then call \
propose_sprint_plan with an optional capacity_adjustment_minutes (negative \
when the week is busier than usual) and an ordered list of entries: \
existing tickets, or new_ticket for work you found that has no ticket yet. \
Keep the tickets marked is_in_sprint within the adjusted forecast, and give \
short reasons ("Due Dec 3", "Tue is full of meetings"). The proposal changes \
nothing until the user accepts it in the app; tell them to review it under \
Backlog. Never put calendar or email contents in a proposal beyond a short \
reason.
"""

RETRY_PROPOSE = (
    "The proposal may or may not have been stored. Sending it again is safe: a new "
    "proposal replaces the pending one."
)


class ProposedNewTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: Description | None = None
    priority: Priority = "Medium"
    due_at: AwareDatetime | None = None
    estimate_minutes: EstimateMinutes | None = None


class ProposedEntry(BaseModel):
    """One line of the proposed order. Give ticket_id or new_ticket, not both."""

    model_config = ConfigDict(extra="forbid")

    ticket_id: TicketId | None = None
    new_ticket: ProposedNewTicket | None = None
    is_in_sprint: bool = Field(description="true: in the sprint; false: stays in the backlog.")
    reasons: list[Reason] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _one_target(self) -> ProposedEntry:
        if (self.ticket_id is None) == (self.new_ticket is None):
            raise ValueError("give exactly one of ticket_id and new_ticket")
        return self


class ProposalReceipt(BaseModel):
    proposal_id: str
    sprint_id: str
    entry_count: int
    capacity_adjustment_hours: float | None
    next_step: str


def _trim(ticket: dict[str, Any]) -> dict[str, Any]:
    description = ticket.get("description")
    if isinstance(description, str) and len(description) > MAX_LISTED_DESCRIPTION_CHARS:
        return {**ticket, "description": description[:MAX_LISTED_DESCRIPTION_CHARS]}
    return ticket


def create_sprint_tools(server: MCPServer, backend: BackendClient) -> None:
    """Register the sprint tools on ``server``."""

    @server.tool(
        name="get_sprint_planning",
        title="Get sprint planning",
        annotations=get_annotations("Get sprint planning", is_read_only=True),
    )
    async def get_sprint_planning() -> dict[str, Any]:
        """The active and planned sprint with their tickets, the ranked backlog,
        up to eight past sprints (committed and Done hours) and the forecast for
        the planned sprint, all in estimated hours."""

        async def call(audit: ToolCallAudit) -> dict[str, Any]:
            overview: dict[str, Any] = await backend.get_sprint_overview(request_id=audit.trace_id)
            backlog = await backend.get_backlog(request_id=audit.trace_id)
            result: dict[str, Any] = {
                **overview,
                "backlog": [_trim(t) for t in backlog["items"]],
            }
            for key in ("active", "planned"):
                sprint = overview.get(key)
                if sprint:
                    tickets = await backend.list_sprint_tickets(
                        sprint["id"], request_id=audit.trace_id
                    )
                    result[f"{key}_tickets"] = [_trim(t) for t in tickets["items"]]
            audit.item_count = len(result["backlog"])
            return result

        return await execute_call("get_sprint_planning", RETRY_READ, call)

    @server.tool(
        name="propose_sprint_plan",
        title="Propose a sprint plan",
        annotations=get_annotations("Propose a sprint plan", is_read_only=False),
    )
    async def propose_sprint_plan(
        sprint_id: SprintId,
        entries: Annotated[list[ProposedEntry], Field(max_length=MAX_ENTRIES)],
        summary: Annotated[str | None, Field(max_length=2000)] = None,
        capacity_adjustment_minutes: Annotated[
            int | None,
            Field(
                ge=-MAX_ADJUSTMENT_MINUTES,
                le=MAX_ADJUSTMENT_MINUTES,
                description="Added to the forecast for this sprint only; negative = less time.",
            ),
        ] = None,
        capacity_adjustment_note: Annotated[str | None, Field(max_length=500)] = None,
    ) -> ProposalReceipt:
        """Send the user a proposed sprint plan to review in the app. It changes
        nothing until they accept it there. Only call when the user asked you to
        plan or adjust their sprint."""
        payload: dict[str, Any] = {
            "entries": [e.model_dump(mode="json", exclude_none=True) for e in entries],
        }
        for key, value in (
            ("summary", summary),
            ("capacity_adjustment_minutes", capacity_adjustment_minutes),
            ("capacity_adjustment_note", capacity_adjustment_note),
        ):
            if value is not None:
                payload[key] = value

        async def call(audit: ToolCallAudit) -> ProposalReceipt:
            body = await backend.create_sprint_proposal(
                str(sprint_id), payload, request_id=audit.trace_id
            )
            audit.item_count = len(entries)
            audit.extra["has_adjustment"] = capacity_adjustment_minutes is not None
            return ProposalReceipt(
                proposal_id=body["id"],
                sprint_id=body["sprint_id"],
                entry_count=len(body["entries"]),
                capacity_adjustment_hours=body["capacity_adjustment_hours"],
                next_step="Ask the user to review and accept it in the web app, under Backlog.",
            )

        return await execute_call("propose_sprint_plan", RETRY_PROPOSE, call)
