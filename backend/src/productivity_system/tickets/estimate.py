"""The fixed sizes a ticket's time estimate can take (ADR 0006)."""

from typing import Final

# Half an hour, 1, 2, 4, 8 and 16 hours. Coarse on purpose: anything over
# two days should be split into child tickets, and fixed sizes keep
# estimates quick to give and easy to add up.
ESTIMATE_MINUTES: Final = (30, 60, 120, 240, 480, 960)


def is_valid_estimate(minutes: int | None) -> bool:
    """None (not estimated) or one of the fixed sizes."""
    return minutes is None or minutes in ESTIMATE_MINUTES
