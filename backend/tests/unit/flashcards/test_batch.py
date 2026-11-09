"""Batch import rules that need no database: request limits and hashing."""

import pytest
from pydantic import ValidationError

from productivity_system.flashcards.schemas import MAX_BATCH_CARDS, FlashcardBatchCreate
from productivity_system.flashcards.service import NewFlashcard, get_batch_hash


def _cards(n: int) -> list[dict[str, str]]:
    return [{"front": f"q{i}", "back": f"a{i}"} for i in range(n)]


class TestFlashcardBatchCreate:
    def test_accepts_up_to_the_limit(self) -> None:
        batch = FlashcardBatchCreate.model_validate({"cards": _cards(MAX_BATCH_CARDS)})
        assert len(batch.cards) == MAX_BATCH_CARDS

    def test_rejects_over_the_limit(self) -> None:
        with pytest.raises(ValidationError):
            FlashcardBatchCreate.model_validate({"cards": _cards(MAX_BATCH_CARDS + 1)})

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValidationError):
            FlashcardBatchCreate.model_validate({"cards": []})

    def test_reports_the_failing_card_index(self) -> None:
        cards = _cards(3)
        cards[2]["front"] = ""
        with pytest.raises(ValidationError) as info:
            FlashcardBatchCreate.model_validate({"cards": cards})
        assert info.value.errors()[0]["loc"][:2] == ("cards", 2)

    def test_normalizes_tags_per_card(self) -> None:
        batch = FlashcardBatchCreate.model_validate(
            {"cards": [{"front": "q", "back": "a", "tags": [" Go ", "GO"]}]}
        )
        assert batch.cards[0].tags == ["go"]


class TestBatchHash:
    def test_same_cards_same_hash(self) -> None:
        cards = [NewFlashcard(front="q", back="a", tags=("go",))]
        assert get_batch_hash(cards) == get_batch_hash(list(cards))

    def test_any_field_change_changes_hash(self) -> None:
        base = [NewFlashcard(front="q", back="a")]
        assert get_batch_hash(base) != get_batch_hash([NewFlashcard(front="q", back="b")])
        assert get_batch_hash(base) != get_batch_hash(
            [NewFlashcard(front="q", back="a", tags=("x",))]
        )
        assert get_batch_hash(base) != get_batch_hash(
            [NewFlashcard(front="q", back="a", max_iterations=3)]
        )

    def test_order_matters(self) -> None:
        a, b = NewFlashcard(front="1", back="1"), NewFlashcard(front="2", back="2")
        assert get_batch_hash([a, b]) != get_batch_hash([b, a])
