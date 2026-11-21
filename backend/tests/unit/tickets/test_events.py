import uuid
from datetime import UTC, datetime

import pytest

from productivity_system.tickets.events import get_field_changes
from productivity_system.tickets.lifecycle import TicketPriority

BASE = {
    "title": "Write ADR",
    "description": "Long text",
    "priority": TicketPriority.MEDIUM,
    "parent_id": None,
    "start_at": datetime(2026, 11, 18, tzinfo=UTC),
    "due_at": None,
}


def test_no_changes_yields_empty_dict() -> None:
    assert get_field_changes(BASE, dict(BASE)) == {}


def test_schedule_and_priority_changes_keep_both_values() -> None:
    parent = uuid.uuid4()
    after = {
        **BASE,
        "priority": TicketPriority.HIGH,
        "parent_id": parent,
        "due_at": datetime(2026, 11, 20, tzinfo=UTC),
    }
    assert get_field_changes(BASE, after) == {
        "priority": {"from": "Medium", "to": "High"},
        "parent_id": {"from": None, "to": str(parent)},
        "due_at": {"from": None, "to": "2026-11-20T00:00:00+00:00"},
    }


def test_title_and_description_record_only_that_they_changed() -> None:
    after = {**BASE, "title": "Write the ADR", "description": None}
    assert get_field_changes(BASE, after) == {
        "title": {"from": None, "to": None},
        "description": {"from": None, "to": None},
    }


def test_untracked_value_types_are_rejected() -> None:
    with pytest.raises(TypeError):
        get_field_changes(BASE, {**BASE, "due_at": object()})
