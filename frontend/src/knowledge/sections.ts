/**
 * Heading slugs for a material's sections (ADR 0012).
 *
 * Mirrors `get_slug` / `get_heading_text` in
 * `backend/src/productivity_system/knowledge/sections.py`: the backend stores a
 * slug in test citations and `material:<id>#<slug>` links, and the page gives
 * each heading that id so the link lands on it. Change both together.
 */

const HEADING = /^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$/;
const INLINE_LINK = /!?\[([^\]]*)\]\([^)]*\)/g;
const INLINE_MARKUP = /[`*~]/g;
// Python's `\w` in a str pattern: letters and digits in any script, and `_`.
const NOT_SLUG = /[^\p{L}\p{N}_\s-]/gu;
const SEPARATORS = /[\s_-]+/gu;

/** A heading's words without inline Markdown. */
export function getHeadingText(raw: string): string {
  return raw.replace(INLINE_LINK, "$1").replace(INLINE_MARKUP, "").trim();
}

/** Lowercase words joined by hyphens; letters and digits in any script. */
export function getSlug(text: string): string {
  const lowered = getHeadingText(text).toLowerCase().replace(NOT_SLUG, "");
  return lowered.replace(SEPARATORS, "-").replace(/^-+|-+$/g, "") || "section";
}

/** The raw title of an ATX heading line, or null for any other line. */
export function getAtxHeadingTitle(line: string): string | null {
  const match = HEADING.exec(line);
  return match ? (match[2] ?? null) : null;
}

/** Gives repeated slugs a `-1`, `-2` suffix, in document order. */
export function createSlugger(): (base: string) => string {
  const seen = new Map<string, number>();
  return (base) => {
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    return count === 0 ? base : `${base}-${count}`;
  };
}

const MATERIAL_HREF = /^material:([0-9a-fA-F-]{36})(?:#(.*))?$/;

/** The app path a `material:<id>#<slug>` link points to, or null if malformed. */
export function getMaterialPath(href: string): string | null {
  const match = MATERIAL_HREF.exec(href);
  if (!match) return null;
  const [, id, section] = match;
  return section ? `/knowledge/${id}#${encodeURIComponent(section)}` : `/knowledge/${id}`;
}

/** The Markdown that links a material (or one of its sections) from a description. */
export function getMaterialReference(id: string, title: string, section?: string): string {
  const text = title.replace(/[[\]\\]/g, "\\$&");
  return `[${text}](material:${id}${section ? `#${section}` : ""})`;
}
