"""Pure helpers for the ticket history (``ticket_events``)."""

from __future__ import annotations

import enum
import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any

# Fields whose edits are recorded. Title/description edits are recorded as
# "changed" without their text, so history never duplicates long content.
TRACKED_FIELDS = (
    "title",
    "description",
    "priority",
    "parent_id",
    "start_at",
    "due_at",
    "estimate_minutes",
    "sprint_id",
)
_CONTENT_FIELDS = frozenset({"title", "description"})


class TicketEventKind(enum.StrEnum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    UPDATED = "updated"
    ARCHIVED = "archived"
    UNARCHIVED = "unarchived"


def _to_json(value: Any) -> Any:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    raise TypeError(f"Unsupported history value: {type(value).__name__}")


def get_field_changes(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    """Return ``{field: {"from": old, "to": new}}`` for tracked fields that
    differ. Title and description record only that they changed."""
    changes: dict[str, dict[str, Any]] = {}
    for field in TRACKED_FIELDS:
        old, new = before.get(field), after.get(field)
        if old == new:
            continue
        if field in _CONTENT_FIELDS:
            changes[field] = {"from": None, "to": None}
        else:
            changes[field] = {"from": _to_json(old), "to": _to_json(new)}
    return changes
