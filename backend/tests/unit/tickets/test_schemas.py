import pytest
from pydantic import ValidationError

from productivity_system.tickets.lifecycle import TicketPriority
from productivity_system.tickets.schemas import (
    TicketCommentCreate,
    TicketCommentUpdate,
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


@pytest.mark.parametrize("minutes", [30, 60, 120, 240, 480, 960])
def test_create_accepts_each_estimate_size(minutes: int) -> None:
    assert TicketCreate(title="x", estimate_minutes=minutes).estimate_minutes == minutes


@pytest.mark.parametrize("minutes", [0, 45, 90, 1920, -30])
def test_estimate_outside_the_sizes_is_rejected(minutes: int) -> None:
    with pytest.raises(ValidationError):
        TicketCreate(title="x", estimate_minutes=minutes)
    with pytest.raises(ValidationError):
        TicketUpdate(estimate_minutes=minutes)


def test_update_null_estimate_clears_it() -> None:
    u = TicketUpdate.model_validate({"estimate_minutes": None})
    assert u.model_dump(exclude_unset=True) == {"estimate_minutes": None}


def test_comment_body_is_trimmed_but_keeps_inner_line_breaks() -> None:
    comment = TicketCommentCreate(body="\n  line one\n\nline two  \n")
    assert comment.body == "line one\n\nline two"


@pytest.mark.parametrize("body", ["", "   ", "\n\t\n"])
def test_comment_body_must_not_be_blank(body: str) -> None:
    with pytest.raises(ValidationError):
        TicketCommentCreate(body=body)


def test_comment_update_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        TicketCommentUpdate.model_validate({"body": "x", "ticket_id": "y"})
