import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from productivity_system.tickets.estimate import ESTIMATE_MINUTES, is_valid_estimate
from productivity_system.tickets.events import TicketEventKind
from productivity_system.tickets.lifecycle import TicketPriority, TicketStatus


def _check_estimate(value: int | None) -> int | None:
    if not is_valid_estimate(value):
        sizes = ", ".join(str(m) for m in ESTIMATE_MINUTES)
        raise ValueError(f"estimate_minutes must be one of {sizes}")
    return value


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    priority: TicketPriority = TicketPriority.MEDIUM
    parent_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    estimate_minutes: int | None = None

    _validate_estimate = field_validator("estimate_minutes")(_check_estimate)


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    priority: TicketPriority | None = None
    parent_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    estimate_minutes: int | None = None

    _validate_estimate = field_validator("estimate_minutes")(_check_estimate)

    @model_validator(mode="before")
    @classmethod
    def _forbid_null_required_fields(cls, data: Any) -> Any:
        # Non-nullable fields: an explicit `null` is a validation error, while
        # their absence means "leave unchanged" via model_dump(exclude_unset=True).
        # parent_id and due_at are nullable on purpose:
        #   parent_id: null = "promote to root"
        #   due_at:    null = "no deadline"
        #   estimate_minutes: null = "not estimated"
        if isinstance(data, dict):
            for field in ("title", "priority", "start_at"):
                if field in data and data[field] is None:
                    raise ValueError(f"{field} must not be null")
        return data


class TicketStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: TicketStatus


class TicketArchiveUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archived: bool


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    description: str | None
    status: TicketStatus
    priority: TicketPriority
    parent_id: uuid.UUID | None
    start_at: datetime
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    archived_at: datetime | None
    estimate_minutes: int | None
    # NULL = in the backlog (ADR 0008).
    sprint_id: uuid.UUID | None
    # Order in the backlog and in a sprint; lower comes first.
    rank: int
    comment_count: int


class TicketAncestorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    status: TicketStatus


class TicketDetailRead(TicketRead):
    # The chain of parents, root first and the direct parent last; empty
    # for a root ticket.
    ancestors: list[TicketAncestorRead]


COMMENT_BODY_MAX_LENGTH = 10_000


def _check_comment_body(value: str) -> str:
    # Surrounding blank lines are dropped; inner line breaks are kept.
    stripped = value.strip()
    if not stripped:
        raise ValueError("body must not be blank")
    return stripped


class TicketCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=COMMENT_BODY_MAX_LENGTH)

    _validate_body = field_validator("body")(_check_comment_body)


class TicketCommentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=COMMENT_BODY_MAX_LENGTH)

    _validate_body = field_validator("body")(_check_comment_body)


class TicketCommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    ticket_id: uuid.UUID
    body: str
    created_at: datetime
    updated_at: datetime


class TicketCommentListResponse(BaseModel):
    items: list[TicketCommentRead]


class TicketListResponse(BaseModel):
    items: list[TicketRead]
    next_cursor: str | None
    # Count of all tickets matching the filters, not just this page.
    total: int


class TicketFieldChange(BaseModel):
    # None for title/description, whose text history doesn't keep.
    from_: Any = Field(default=None, alias="from", serialization_alias="from")
    to: Any = None

    model_config = ConfigDict(populate_by_name=True)


class TicketEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: TicketEventKind
    from_status: TicketStatus | None
    to_status: TicketStatus | None
    changes: dict[str, TicketFieldChange] | None
    created_at: datetime


class TicketEventListResponse(BaseModel):
    items: list[TicketEventRead]


class PeriodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    start: datetime
    end: datetime


class PeriodSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    done_count: int
    failed_count: int
    done_hours: float
    failed_hours: float
    completion_rate: float | None
    due_count: int
    on_time_count: int
    median_cycle_hours: float | None


class PlanBreakdownRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    planned_count: int
    planned_hours: float
    estimated_count: int
    done_count: int
    done_hours: float
    failed_count: int
    failed_hours: float
    carried_count: int
    carried_hours: float
    unplanned_done_count: int
    unplanned_done_hours: float


class PriorityBreakdownRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    priority: TicketPriority
    planned_count: int
    done_count: int
    planned_hours: float
    done_hours: float


class DayBucketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    start: datetime
    done_count: int
    failed_count: int
    done_hours: float
    failed_hours: float


class WeekBucketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    start: datetime
    done_count: int
    done_hours: float
    is_complete: bool


class AttentionItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ticket_id: uuid.UUID
    title: str
    status: TicketStatus
    priority: TicketPriority
    estimate_minutes: int | None
    reason: Literal["overdue", "stuck"]
    since: datetime


class GoalProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ticket_id: uuid.UUID
    title: str
    children_count: int
    children_done_count: int
    children_hours: float
    children_done_hours: float
    done_in_period_count: int


class SlipBucketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    key: Literal["on_time", "under_1_day", "1_to_3_days", "3_to_7_days", "over_7_days"]
    count: int
    hours: float


class SlipTicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ticket_id: uuid.UUID
    title: str
    priority: TicketPriority
    estimate_minutes: int | None
    due_at: datetime
    resolved_at: datetime
    slip_days: float


class SlipWeekRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    start: datetime
    finished_count: int
    late_count: int
    median_slip_days: float | None
    is_complete: bool


class SlipSummaryRead(BaseModel):
    """Done leaf tickets with a due date resolved in the period. Slip is
    days past the end of the due day; median, average and max are over
    the late ones only. ``open_*`` is open work already past due, now."""

    model_config = ConfigDict(from_attributes=True)
    finished_count: int
    finished_hours: float
    late_count: int
    late_hours: float
    median_slip_days: float | None
    average_slip_days: float | None
    max_slip_days: float | None
    previous_median_slip_days: float | None
    buckets: list[SlipBucketRead]
    tickets: list[SlipTicketRead]
    open_late_count: int
    open_max_slip_days: float | None
    weeks: list[SlipWeekRead]


class TicketStatsResponse(BaseModel):
    """Progress for ``period`` in ticket counts and estimated hours.

    Hours are estimated hours over estimated leaf tickets only. ``previous``
    is the period of the same length just before. ``weeks`` are the eight
    seven-day windows ending at ``period.end``.
    """

    model_config = ConfigDict(from_attributes=True)
    period: PeriodRead
    weekly_capacity_hours: int | None
    period_capacity_hours: float | None
    current: PeriodSummaryRead
    previous: PeriodSummaryRead
    plan: PlanBreakdownRead
    by_priority: list[PriorityBreakdownRead]
    days: list[DayBucketRead]
    weeks: list[WeekBucketRead]
    velocity_hours: float | None
    attention: list[AttentionItemRead]
    goals: list[GoalProgressRead]
    slip: SlipSummaryRead
