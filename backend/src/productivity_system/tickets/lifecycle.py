import enum
from dataclasses import dataclass
from datetime import UTC, datetime


class TicketStatus(enum.StrEnum):
    OPEN = "Open"
    DOING = "Doing"
    DONE = "Done"
    FAILED = "Failed"


class TicketPriority(enum.StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


_TERMINAL: frozenset[TicketStatus] = frozenset({TicketStatus.DONE, TicketStatus.FAILED})

_TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    TicketStatus.OPEN: frozenset({TicketStatus.DOING, TicketStatus.FAILED}),
    TicketStatus.DOING: frozenset({TicketStatus.DONE, TicketStatus.FAILED, TicketStatus.OPEN}),
    TicketStatus.DONE: frozenset({TicketStatus.OPEN}),
    TicketStatus.FAILED: frozenset({TicketStatus.OPEN}),
}


class InvalidTransitionError(ValueError):
    def __init__(self, src: TicketStatus, dst: TicketStatus) -> None:
        super().__init__(f"Cannot transition from {src.value} to {dst.value}")
        self.src = src
        self.dst = dst


@dataclass(frozen=True)
class TransitionResult:
    new_status: TicketStatus
    resolved_at: datetime | None


def apply_transition(
    current: TicketStatus,
    target: TicketStatus,
    *,
    now: datetime | None = None,
) -> TransitionResult:
    if target not in _TRANSITIONS[current]:
        raise InvalidTransitionError(current, target)

    moment = now if now is not None else datetime.now(UTC)
    resolved_at = moment if target in _TERMINAL else None
    return TransitionResult(new_status=target, resolved_at=resolved_at)
