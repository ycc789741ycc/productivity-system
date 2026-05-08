from datetime import UTC, datetime

import pytest

from productivity_system.tickets.lifecycle import (
    InvalidTransitionError,
    TicketStatus,
    apply_transition,
)


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        (TicketStatus.OPEN, TicketStatus.DOING),
        (TicketStatus.OPEN, TicketStatus.FAILED),
        (TicketStatus.DOING, TicketStatus.DONE),
        (TicketStatus.DOING, TicketStatus.FAILED),
        (TicketStatus.DOING, TicketStatus.OPEN),
        (TicketStatus.DONE, TicketStatus.OPEN),
        (TicketStatus.FAILED, TicketStatus.OPEN),
    ],
)
def test_allowed_transitions(src: TicketStatus, dst: TicketStatus) -> None:
    result = apply_transition(src, dst)
    assert result.new_status == dst


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        (TicketStatus.OPEN, TicketStatus.DONE),
        (TicketStatus.OPEN, TicketStatus.OPEN),
        (TicketStatus.DOING, TicketStatus.DOING),
        (TicketStatus.DONE, TicketStatus.DOING),
        (TicketStatus.DONE, TicketStatus.FAILED),
        (TicketStatus.FAILED, TicketStatus.DOING),
        (TicketStatus.FAILED, TicketStatus.DONE),
    ],
)
def test_disallowed_transitions(src: TicketStatus, dst: TicketStatus) -> None:
    with pytest.raises(InvalidTransitionError):
        apply_transition(src, dst)


def test_resolved_at_set_when_entering_terminal() -> None:
    moment = datetime(2026, 5, 7, 12, 0, tzinfo=UTC)
    result = apply_transition(TicketStatus.DOING, TicketStatus.DONE, now=moment)
    assert result.resolved_at == moment


def test_resolved_at_cleared_on_reopen() -> None:
    result = apply_transition(TicketStatus.DONE, TicketStatus.OPEN)
    assert result.resolved_at is None


def test_resolved_at_cleared_when_rolling_back_to_open() -> None:
    result = apply_transition(TicketStatus.DOING, TicketStatus.OPEN)
    assert result.resolved_at is None
