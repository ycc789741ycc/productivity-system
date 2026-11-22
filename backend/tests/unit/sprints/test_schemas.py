"""Validation of sprint, order and proposal payloads."""

import uuid

import pytest
from pydantic import ValidationError

from productivity_system.sprints.schemas import (
    BacklogOrderUpdate,
    ProposalApply,
    ProposalCreate,
    ProposalEntry,
    SprintCreate,
    SprintUpdate,
)


def test_sprint_start_needs_a_utc_offset() -> None:
    with pytest.raises(ValidationError):
        SprintCreate.model_validate({"start_at": "2026-11-23T00:00:00"})
    assert SprintCreate.model_validate({"start_at": "2026-11-23T00:00:00+09:00"}).goal is None


def test_adjustment_is_bounded() -> None:
    with pytest.raises(ValidationError):
        SprintUpdate.model_validate({"capacity_adjustment_minutes": 6001})
    assert SprintUpdate.model_validate({"capacity_adjustment_minutes": -90})


def test_order_rejects_repeats() -> None:
    tid = uuid.uuid4()
    with pytest.raises(ValidationError):
        BacklogOrderUpdate.model_validate({"ticket_ids": [str(tid), str(tid)]})


def test_entry_names_exactly_one_target() -> None:
    with pytest.raises(ValidationError):
        ProposalEntry.model_validate({"is_in_sprint": True})
    with pytest.raises(ValidationError):
        ProposalEntry.model_validate(
            {"ticket_id": str(uuid.uuid4()), "new_ticket": {"title": "x"}, "is_in_sprint": True}
        )


def test_entry_reasons_are_trimmed_and_bounded() -> None:
    entry = ProposalEntry.model_validate(
        {"ticket_id": str(uuid.uuid4()), "is_in_sprint": False, "reasons": [" Due Dec 3 ", " "]}
    )
    assert entry.reasons == ["Due Dec 3"]
    with pytest.raises(ValidationError):
        ProposalEntry.model_validate(
            {"ticket_id": str(uuid.uuid4()), "is_in_sprint": False, "reasons": ["x" * 121]}
        )


def test_new_ticket_estimate_uses_the_fixed_sizes() -> None:
    with pytest.raises(ValidationError):
        ProposalEntry.model_validate(
            {"new_ticket": {"title": "Reply", "estimate_minutes": 45}, "is_in_sprint": True}
        )


def test_proposal_needs_something_and_no_duplicate_tickets() -> None:
    with pytest.raises(ValidationError):
        ProposalCreate.model_validate({"summary": "nothing"})
    tid = str(uuid.uuid4())
    with pytest.raises(ValidationError):
        ProposalCreate.model_validate(
            {
                "entries": [
                    {"ticket_id": tid, "is_in_sprint": True},
                    {"ticket_id": tid, "is_in_sprint": False},
                ]
            }
        )
    assert ProposalCreate.model_validate({"capacity_adjustment_minutes": -90}).entries == []


def test_apply_indexes_are_distinct_and_non_negative() -> None:
    with pytest.raises(ValidationError):
        ProposalApply.model_validate({"accepted_entries": [1, 1]})
    with pytest.raises(ValidationError):
        ProposalApply.model_validate({"accepted_entries": [-1]})


def test_update_fields_are_all_optional() -> None:
    assert SprintUpdate.model_validate({"goal": "x"}).model_dump(exclude_unset=True) == {
        "goal": "x"
    }
