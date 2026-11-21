import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from productivity_system.tickets.events import TicketEventKind
from productivity_system.tickets.lifecycle import TicketPriority, TicketStatus


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    priority: TicketPriority = TicketPriority.MEDIUM
    parent_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    priority: TicketPriority | None = None
    parent_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None

    @model_validator(mode="before")
    @classmethod
    def _forbid_null_required_fields(cls, data: Any) -> Any:
        # Non-nullable fields: an explicit `null` is a validation error, while
        # their absence means "leave unchanged" via model_dump(exclude_unset=True).
        # parent_id and due_at are nullable on purpose:
        #   parent_id: null = "promote to root"
        #   due_at:    null = "no deadline"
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
