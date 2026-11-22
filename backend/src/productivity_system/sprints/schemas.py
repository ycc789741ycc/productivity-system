"""Request and response bodies for sprints, the backlog and plan proposals."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from productivity_system.sprints.forecast import ForecastBasis
from productivity_system.sprints.models import (
    MAX_ADJUSTMENT_MINUTES,
    ProposalStatus,
    SprintStatus,
)
from productivity_system.tickets.estimate import ESTIMATE_MINUTES, is_valid_estimate
from productivity_system.tickets.lifecycle import TicketPriority
from productivity_system.tickets.schemas import TicketRead

MAX_ORDERED_TICKETS = 500
MAX_PROPOSAL_ENTRIES = 100
MAX_REASONS = 5
MAX_REASON_CHARS = 120


class BacklogTicketRead(TicketRead):
    """A ticket as the backlog and sprint lists show it."""

    parent_title: str | None = None
    # In a sprint list: the ticket came over unfinished from a closed sprint.
    is_carried_over: bool = False


class BacklogResponse(BaseModel):
    items: list[BacklogTicketRead]
    total_hours: float
    unestimated_count: int


class BacklogOrderUpdate(BaseModel):
    """Puts these tickets first, in this order; every other open ticket keeps
    its relative order after them."""

    model_config = ConfigDict(extra="forbid")
    ticket_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_ORDERED_TICKETS)

    @field_validator("ticket_ids")
    @classmethod
    def _unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("ticket_ids must not repeat")
        return value


class SprintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The sprint's first moment, usually the caller's local midnight. It
    # lasts the user's sprint length in weeks.
    start_at: AwareDatetime
    goal: str | None = Field(default=None, max_length=200)


class SprintUpdate(BaseModel):
    """PATCH: absent fields stay; null clears goal or the adjustment."""

    model_config = ConfigDict(extra="forbid")
    goal: str | None = Field(default=None, max_length=200)
    capacity_adjustment_minutes: int | None = Field(
        default=None, ge=-MAX_ADJUSTMENT_MINUTES, le=MAX_ADJUSTMENT_MINUTES
    )
    capacity_adjustment_note: str | None = Field(default=None, max_length=500)


class SprintRead(BaseModel):
    id: uuid.UUID
    number: int
    goal: str | None
    status: SprintStatus
    start_at: datetime
    end_at: datetime
    # Snapshots: forecast and committed at start, done at close.
    forecast_hours: float | None
    committed_hours: float | None
    done_hours: float | None
    capacity_adjustment_hours: float | None
    capacity_adjustment_note: str | None
    started_at: datetime | None
    closed_at: datetime | None
    # Live, over the sprint's leaf tickets.
    ticket_count: int
    open_ticket_count: int
    unestimated_count: int
    scope_hours: float
    done_now_hours: float


class ForecastRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sprint_weeks: float
    basis: ForecastBasis
    closed_sprint_count: int
    velocity_hours: float | None
    low_hours: float | None
    high_hours: float | None
    adjustment_hours: float
    forecast_hours: float | None


class SprintOverviewRead(BaseModel):
    active: SprintRead | None
    planned: SprintRead | None
    sprint_length_weeks: int
    weekly_capacity_hours: int | None
    # For the planned sprint, or for the next one when none is planned.
    forecast: ForecastRead
    # Up to eight closed sprints and the active one, oldest first.
    history: list[SprintRead]


class SprintListResponse(BaseModel):
    items: list[SprintRead]


class SprintTicketsResponse(BaseModel):
    items: list[BacklogTicketRead]


class SprintCloseResponse(BaseModel):
    closed: SprintRead
    next: SprintRead
    moved_ticket_count: int


class ProposalNewTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    priority: TicketPriority = TicketPriority.MEDIUM
    due_at: AwareDatetime | None = None
    estimate_minutes: int | None = None

    @field_validator("estimate_minutes")
    @classmethod
    def _estimate(cls, value: int | None) -> int | None:
        if not is_valid_estimate(value):
            sizes = ", ".join(str(m) for m in ESTIMATE_MINUTES)
            raise ValueError(f"estimate_minutes must be one of {sizes}")
        return value


class ProposalEntry(BaseModel):
    """One line of the proposed order: an existing ticket or a new one."""

    model_config = ConfigDict(extra="forbid")
    ticket_id: uuid.UUID | None = None
    new_ticket: ProposalNewTicket | None = None
    # Whether the ticket should be in the sprint (true) or the backlog.
    is_in_sprint: bool
    reasons: list[str] = Field(default_factory=list, max_length=MAX_REASONS)

    @field_validator("reasons")
    @classmethod
    def _reasons(cls, value: list[str]) -> list[str]:
        cleaned = [r.strip() for r in value if r.strip()]
        if any(len(r) > MAX_REASON_CHARS for r in cleaned):
            raise ValueError(f"each reason is at most {MAX_REASON_CHARS} characters")
        return cleaned

    @model_validator(mode="after")
    def _one_target(self) -> ProposalEntry:
        if (self.ticket_id is None) == (self.new_ticket is None):
            raise ValueError("give exactly one of ticket_id and new_ticket")
        return self


class ProposalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str | None = Field(default=None, max_length=2000)
    capacity_adjustment_minutes: int | None = Field(
        default=None, ge=-MAX_ADJUSTMENT_MINUTES, le=MAX_ADJUSTMENT_MINUTES
    )
    capacity_adjustment_note: str | None = Field(default=None, max_length=500)
    entries: list[ProposalEntry] = Field(default_factory=list, max_length=MAX_PROPOSAL_ENTRIES)

    @model_validator(mode="after")
    def _check(self) -> ProposalCreate:
        ids = [e.ticket_id for e in self.entries if e.ticket_id is not None]
        if len(set(ids)) != len(ids):
            raise ValueError("a ticket appears in entries more than once")
        if not self.entries and self.capacity_adjustment_minutes is None:
            raise ValueError("propose a capacity adjustment, entries, or both")
        return self


class ProposalEntryRead(BaseModel):
    ticket_id: uuid.UUID | None
    new_ticket: ProposalNewTicket | None
    is_in_sprint: bool
    reasons: list[str]
    # The ticket as it is now; None for a new ticket or one since deleted.
    ticket: BacklogTicketRead | None
    is_missing: bool


class ProposalRead(BaseModel):
    id: uuid.UUID
    sprint_id: uuid.UUID
    status: ProposalStatus
    summary: str | None
    capacity_adjustment_hours: float | None
    capacity_adjustment_note: str | None
    entries: list[ProposalEntryRead]
    created_at: datetime
    resolved_at: datetime | None


class ProposalApply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_adjustment_accepted: bool = False
    # Indexes into the proposal's entries.
    accepted_entries: list[int] = Field(default_factory=list, max_length=MAX_PROPOSAL_ENTRIES)

    @field_validator("accepted_entries")
    @classmethod
    def _indexes(cls, value: list[int]) -> list[int]:
        if any(i < 0 for i in value) or len(set(value)) != len(value):
            raise ValueError("accepted_entries are distinct, non-negative indexes")
        return value


class ProposalApplyResponse(BaseModel):
    proposal: ProposalRead
    created_ticket_ids: list[uuid.UUID]
    # Entries accepted but not applied: their ticket was deleted or resolved.
    skipped_entries: list[int]


def dump_entries(entries: list[ProposalEntry]) -> list[dict[str, Any]]:
    return [e.model_dump(mode="json") for e in entries]
