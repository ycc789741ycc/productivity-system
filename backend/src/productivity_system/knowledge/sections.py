"""Pure helpers over a material's Markdown body (ADR 0012).

- Sections: every ATX heading (``#`` to ``######``) starts one; it runs until
  the next heading of the same or a higher level. Headings inside fenced code
  blocks don't count. A section's slug is the id the web app gives the
  heading, so ``material:<id>#<slug>`` links and test citations land on it.
- References: a ticket description links a material as
  ``[text](material:<id>)`` or ``[text](material:<id>#<slug>)``.

The slug rule is mirrored in ``frontend/src/knowledge/sections.ts``; change
both together.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

# A citation's excerpt is a snapshot, not a copy of the whole material.
MAX_EXCERPT_CHARS = 2000

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_INLINE_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_INLINE_MARKUP = re.compile(r"[`*~]")
_NOT_SLUG = re.compile(r"[^\w\s-]")
_SEPARATORS = re.compile(r"[\s_-]+")
_REFERENCE = re.compile(
    r"\]\(material:([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
    r"(?:#[^)\s]*)?\)"
)


@dataclass(frozen=True)
class Section:
    slug: str
    title: str
    text: str


class CitationError(ValueError):
    """A test question cites a section its material doesn't have."""


def get_heading_text(raw: str) -> str:
    """A heading's words without inline Markdown, as the web app shows them."""
    text = _INLINE_LINK.sub(r"\1", raw)
    return _INLINE_MARKUP.sub("", text).strip()


def get_slug(text: str) -> str:
    """Lowercase words joined by hyphens; letters and digits in any script."""
    lowered = _NOT_SLUG.sub("", get_heading_text(text).lower())
    return _SEPARATORS.sub("-", lowered).strip("-") or "section"


def get_sections(body: str | None) -> list[Section]:
    if not body:
        return []
    lines = body.splitlines()
    headings: list[tuple[int, int, str]] = []  # (line index, level, title)
    fence: str | None = None
    for index, line in enumerate(lines):
        opened = _FENCE.match(line)
        if fence is not None:
            if opened and opened.group(1)[0] == fence[0] and len(opened.group(1)) >= len(fence):
                fence = None
            continue
        if opened:
            fence = opened.group(1)
            continue
        match = _HEADING.match(line)
        if match:
            headings.append((index, len(match.group(1)), get_heading_text(match.group(2))))

    sections: list[Section] = []
    seen: dict[str, int] = {}
    for position, (start, level, title) in enumerate(headings):
        end = len(lines)
        for later_start, later_level, _ in headings[position + 1 :]:
            if later_level <= level:
                end = later_start
                break
        base = get_slug(title)
        count = seen.get(base, 0)
        seen[base] = count + 1
        slug = base if count == 0 else f"{base}-{count}"
        text = "\n".join(lines[start + 1 : end]).strip()
        sections.append(Section(slug=slug, title=title, text=text))
    return sections


def get_citation(
    material_id: uuid.UUID, material_title: str, body: str | None, section: str | None
) -> dict[str, str | None]:
    """The snapshot a test question keeps of the material it draws on.

    ``section`` may be a slug or a heading's words. ``None`` cites the whole
    material, with no excerpt."""
    citation: dict[str, str | None] = {
        "material_id": str(material_id),
        "material_title": material_title,
        "section": None,
        "section_title": None,
        "excerpt": None,
    }
    if section is None:
        return citation
    wanted = get_slug(section)
    sections = get_sections(body)
    found = next((s for s in sections if s.slug in (section, wanted)), None)
    if found is None:
        names = ", ".join(f"{s.slug} ({s.title})" for s in sections) or "none"
        raise CitationError(
            f"Material {material_title!r} has no section {section!r}. Its sections: {names}"
        )
    citation["section"] = found.slug
    citation["section_title"] = found.title
    citation["excerpt"] = found.text[:MAX_EXCERPT_CHARS] or None
    return citation


def get_material_references(markdown: str | None) -> list[uuid.UUID]:
    """Material ids linked from ``markdown``, first mention first, once each."""
    if not markdown:
        return []
    found = (uuid.UUID(match.group(1)) for match in _REFERENCE.finditer(markdown))
    return list(dict.fromkeys(found))
