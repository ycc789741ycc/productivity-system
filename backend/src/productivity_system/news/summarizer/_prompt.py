"""Shared prompt + parsing for the LLM-backed summarizers."""

from __future__ import annotations

import json
import logging
import re

from productivity_system.news.summarizer.base import (
    SUMMARY_INPUT_CHAR_LIMIT,
    SUMMARY_MAX_BULLETS,
    SUMMARY_MIN_BULLETS,
)

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = (
    "You summarize news/blog posts into terse, factual bullet points for a "
    "personal reader. Rules:\n"
    f"- Output ONLY a JSON array of {SUMMARY_MIN_BULLETS}-{SUMMARY_MAX_BULLETS} "
    "strings, each one bullet point.\n"
    "- Each bullet is one sentence, <= 30 words, plain ASCII punctuation.\n"
    "- Cover the most important facts first; skip preamble, marketing, and "
    "calls to action.\n"
    "- If the input is too short or empty to summarize, output []."
)


def build_user_prompt(title: str, text: str) -> str:
    truncated = text[:SUMMARY_INPUT_CHAR_LIMIT]
    return f"Article title: {title}\n\nArticle body:\n{truncated}\n\nReturn the JSON array now."


# A JSON array of strings, allowing whitespace and newlines inside. We
# require the array to begin with a quoted string so that prose like
# "[1] see [\"a\",\"b\"]" doesn't capture the false-positive "[1]".
_STRING_ARRAY_RE = re.compile(
    r'\[\s*"(?:\\.|[^"\\])*"(?:\s*,\s*"(?:\\.|[^"\\])*")*\s*\]',
    re.DOTALL,
)


def parse_bullets(raw: str) -> list[str]:
    """Best-effort parse of the model's response into a bullet list.

    Tolerant: if the model wrapped the array in prose, we look for the
    largest valid JSON string-array anywhere in the response. Bullets are
    trimmed, deduplicated (case-insensitive), and capped at
    SUMMARY_MAX_BULLETS.
    """
    candidate: str | None = None
    stripped = raw.strip()
    if stripped.startswith("["):
        candidate = stripped
    else:
        # Prefer the longest match — if the model emits multiple bracketed
        # spans (e.g. "[1] see ['a','b']"), the longer one is almost always
        # the actual answer.
        matches = _STRING_ARRAY_RE.findall(raw)
        if matches:
            candidate = max(matches, key=len)
    if candidate is None:
        logger.warning("summarizer response did not contain a JSON string array")
        return []
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        logger.warning("summarizer response was not valid JSON")
        return []
    if not isinstance(parsed, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in parsed:
        if not isinstance(item, str):
            continue
        trimmed = item.strip()
        if not trimmed:
            continue
        key = trimmed.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(trimmed)
        if len(out) >= SUMMARY_MAX_BULLETS:
            break
    return out
