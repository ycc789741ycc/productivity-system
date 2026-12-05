"""Validation of material and learning-map inputs (ADR 0012)."""

import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from productivity_system.knowledge.schemas import (
    MaterialCreate,
    MaterialUpdate,
    SkillMaterialInput,
)
from productivity_system.learning.schemas import SkillInput


def test_material_normalises_tags_and_blank_body() -> None:
    material = MaterialCreate(title="  MVCC  ", body="  \n ", tags=["Postgres", "postgres "])

    assert material.title == "MVCC"
    assert material.body is None
    assert material.tags == ["postgres"]


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "ftp://example.com/a", "example.com/page", "https://"]
)
def test_a_source_must_be_an_http_url(url: str) -> None:
    with pytest.raises(ValidationError, match="http or https"):
        MaterialCreate(title="T", sources=[{"url": url}])


def test_a_source_keeps_its_url_and_title() -> None:
    material = MaterialCreate(
        title="T", sources=[{"url": " https://postgresql.org/docs ", "title": "Docs"}]
    )

    assert material.sources[0].url == "https://postgresql.org/docs"
    assert material.sources[0].title == "Docs"


def test_an_update_needs_a_field_and_cannot_clear_the_title() -> None:
    with pytest.raises(ValidationError, match="at least one field"):
        MaterialUpdate()
    with pytest.raises(ValidationError, match="title cannot be cleared"):
        MaterialUpdate(title=None)

    assert MaterialUpdate(body=None).model_fields_set == {"body"}


def test_a_skill_material_is_either_an_id_or_a_new_material() -> None:
    with pytest.raises(ValidationError, match="either material_id"):
        SkillMaterialInput()
    with pytest.raises(ValidationError, match="either material_id"):
        SkillMaterialInput(material_id=uuid.uuid4(), title="Both")
    with pytest.raises(ValidationError, match="only material_id"):
        SkillMaterialInput(material_id=uuid.uuid4(), tags=["x"])

    assert SkillMaterialInput(title="New").get_fields().title == "New"


def _skill(**overrides: Any) -> dict[str, Any]:
    return {
        "key": "mvcc",
        "title": "MVCC",
        "questions": [
            {
                "kind": "Open",
                "prompt": "Why?",
                "rubric": ["One"],
                "citation": {"material": 1, "section": "horizon"},
            }
        ],
        "materials": [{"title": "A"}, {"title": "B"}],
        **overrides,
    }


def test_a_question_cites_one_of_its_skills_materials() -> None:
    skill = SkillInput.model_validate(_skill())

    assert skill.questions[0].citation is not None
    assert skill.questions[0].citation.material == 1


def test_a_citation_past_the_reading_list_is_refused() -> None:
    with pytest.raises(ValidationError, match="has 1 materials"):
        SkillInput.model_validate(_skill(materials=[{"title": "Only"}]))


def test_every_skill_needs_a_reading_list() -> None:
    with pytest.raises(ValidationError, match="materials"):
        SkillInput.model_validate(
            _skill(materials=[], questions=[{"kind": "Open", "prompt": "Why?", "rubric": ["One"]}])
        )
