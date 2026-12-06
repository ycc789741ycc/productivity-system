"""Unit tests for FlashcardCreate / FlashcardUpdate tag validation."""

import pytest
from pydantic import ValidationError

from productivity_system.flashcards.schemas import FlashcardCreate, FlashcardUpdate


def _create(tags: list[str]) -> FlashcardCreate:
    return FlashcardCreate(front="q", back="a", tags=tags)


class TestTagNormalization:
    def test_strips_whitespace_and_lowercases(self) -> None:
        card = _create(["  Python  ", "JAVA"])
        assert card.tags == ["python", "java"]

    def test_deduplicates(self) -> None:
        card = _create(["go", "GO", " Go "])
        assert card.tags == ["go"]

    def test_empty_list_allowed(self) -> None:
        card = _create([])
        assert card.tags == []

    def test_rejects_empty_string(self) -> None:
        with pytest.raises(ValidationError, match="empty or whitespace-only"):
            _create([""])

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(ValidationError, match="empty or whitespace-only"):
            _create(["   "])

    def test_rejects_tag_over_50_chars(self) -> None:
        with pytest.raises(ValidationError, match="exceeds 50"):
            _create(["x" * 51])

    def test_accepts_tag_of_exactly_50_chars(self) -> None:
        card = _create(["x" * 50])
        assert len(card.tags[0]) == 50

    def test_rejects_more_than_20_tags(self) -> None:
        with pytest.raises(ValidationError, match="at most 20"):
            _create([str(i) for i in range(21)])

    def test_accepts_exactly_20_tags(self) -> None:
        card = _create([str(i) for i in range(20)])
        assert len(card.tags) == 20


class TestFlashcardUpdateTags:
    def test_absent_tags_not_in_model_dump(self) -> None:
        upd = FlashcardUpdate(front="new")
        assert "tags" not in upd.model_dump(exclude_unset=True)

    def test_empty_list_replaces_all_tags(self) -> None:
        upd = FlashcardUpdate(tags=[])
        assert upd.model_dump(exclude_unset=True)["tags"] == []

    def test_null_tags_raises(self) -> None:
        with pytest.raises(ValidationError, match="tags must not be null"):
            FlashcardUpdate.model_validate({"tags": None})

    def test_tags_normalized_in_update(self) -> None:
        upd = FlashcardUpdate(tags=["  Rust  ", "rust"])
        assert upd.tags == ["rust"]
