import pytest
from pydantic import ValidationError

from productivity_system.tickets.lifecycle import TicketPriority
from productivity_system.tickets.schemas import (
    TicketCreate,
    TicketStatusUpdate,
    TicketUpdate,
)


def test_create_requires_nonempty_title() -> None:
    with pytest.raises(ValidationError):
        TicketCreate(title="", priority=TicketPriority.LOW)


def test_create_defaults_priority_to_medium() -> None:
    t = TicketCreate(title="A ticket")
    assert t.priority == TicketPriority.MEDIUM


def test_create_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        TicketCreate.model_validate({"title": "x", "unknown": 1})


def test_update_rejects_status_field() -> None:
    with pytest.raises(ValidationError):
        TicketUpdate.model_validate({"status": "Done"})


def test_update_partial_dump_excludes_unset() -> None:
    u = TicketUpdate(title="new")
    assert u.model_dump(exclude_unset=True) == {"title": "new"}


def test_status_update_requires_valid_enum() -> None:
    with pytest.raises(ValidationError):
        TicketStatusUpdate.model_validate({"status": "Wat"})


def test_update_rejects_null_title() -> None:
    with pytest.raises(ValidationError):
        TicketUpdate.model_validate({"title": None})


def test_update_rejects_null_priority() -> None:
    with pytest.raises(ValidationError):
        TicketUpdate.model_validate({"priority": None})


def test_update_allows_null_description() -> None:
    u = TicketUpdate.model_validate({"description": None})
    assert u.description is None
    assert u.model_dump(exclude_unset=True) == {"description": None}
