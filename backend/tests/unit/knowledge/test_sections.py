"""Sections, citations and material references in Markdown (ADR 0012)."""

import uuid

import pytest

from productivity_system.knowledge.sections import (
    MAX_EXCERPT_CHARS,
    CitationError,
    get_citation,
    get_material_references,
    get_sections,
    get_slug,
)

BODY = """\
Intro before any heading.

## Row versions
An UPDATE writes a new version.

### Visibility
Readers pick the version their snapshot sees.

## The **xmin** horizon
VACUUM waits for old transactions.

```sql
# not a heading
SELECT 1;
```

## Row versions
Same words again.
"""

MATERIAL_ID = uuid.UUID("7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6")


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("Row versions", "row-versions"),
        ("The **xmin** horizon", "the-xmin-horizon"),
        ("§2 What it means: for the stats query?", "2-what-it-means-for-the-stats-query"),
        ("[Linked](https://example.com) heading", "linked-heading"),
        ("snake_case   and--dashes", "snake-case-and-dashes"),
        ("資料庫 索引", "資料庫-索引"),
        ("!!!", "section"),
    ],
)
def test_slug_keeps_letters_and_digits_in_any_script(text: str, slug: str) -> None:
    assert get_slug(text) == slug


def test_sections_follow_headings_and_skip_code_blocks() -> None:
    sections = get_sections(BODY)

    assert [(s.slug, s.title) for s in sections] == [
        ("row-versions", "Row versions"),
        ("visibility", "Visibility"),
        ("the-xmin-horizon", "The xmin horizon"),
        ("row-versions-1", "Row versions"),
    ]


def test_a_section_runs_until_the_next_heading_of_its_level_or_higher() -> None:
    by_slug = {s.slug: s for s in get_sections(BODY)}

    assert "Readers pick" in by_slug["row-versions"].text
    assert by_slug["visibility"].text == "Readers pick the version their snapshot sees."
    assert "# not a heading" in by_slug["the-xmin-horizon"].text


def test_no_body_has_no_sections() -> None:
    assert get_sections(None) == []
    assert get_sections("Just a paragraph.") == []


def test_citation_snapshots_the_section_by_slug_or_by_heading_words() -> None:
    by_slug = get_citation(MATERIAL_ID, "MVCC", BODY, "visibility")
    by_words = get_citation(MATERIAL_ID, "MVCC", BODY, "The xmin horizon")

    assert by_slug == {
        "material_id": str(MATERIAL_ID),
        "material_title": "MVCC",
        "section": "visibility",
        "section_title": "Visibility",
        "excerpt": "Readers pick the version their snapshot sees.",
    }
    assert by_words["section"] == "the-xmin-horizon"


def test_citing_the_whole_material_keeps_no_excerpt() -> None:
    citation = get_citation(MATERIAL_ID, "MVCC", BODY, None)

    assert citation["section"] is None
    assert citation["excerpt"] is None


def test_citing_a_missing_section_names_the_ones_there() -> None:
    with pytest.raises(CitationError) as error:
        get_citation(MATERIAL_ID, "MVCC", BODY, "Locks")

    assert "row-versions (Row versions)" in str(error.value)


def test_a_long_section_excerpt_is_cut() -> None:
    body = "## Long\n" + "x" * (MAX_EXCERPT_CHARS + 50)

    citation = get_citation(MATERIAL_ID, "Long", body, "long")

    assert citation["excerpt"] is not None
    assert len(citation["excerpt"]) == MAX_EXCERPT_CHARS


def test_references_are_material_links_once_each_in_order() -> None:
    other = uuid.uuid4()
    markdown = (
        f"See [MVCC §2](material:{MATERIAL_ID}#the-xmin-horizon) and "
        f"[indexes](material:{other}), then [MVCC again](material:{MATERIAL_ID}). "
        "Not these: [web](https://example.com), material:not-a-link, "
        "[broken](material:1234)."
    )

    assert get_material_references(markdown) == [MATERIAL_ID, other]
    assert get_material_references(None) == []
