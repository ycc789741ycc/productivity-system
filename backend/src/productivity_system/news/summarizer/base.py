"""Summarizer Protocol.

Concrete implementations live in sibling modules. The factory in
``factory.py`` is the only place that decides which one to use, based on
``Settings.news_ai_provider``.
"""

from __future__ import annotations

from typing import Protocol

# We always ask the model for between MIN and MAX bullets. Returning
# fewer is allowed (short articles); returning more gets truncated.
SUMMARY_MIN_BULLETS = 3
SUMMARY_MAX_BULLETS = 5
# Cap the article text we send to the model. 12k chars ≈ 3-4k tokens, plenty
# to capture the lede/key points of a typical post without ballooning cost.
SUMMARY_INPUT_CHAR_LIMIT = 12_000


class Summarizer(Protocol):
    async def summarize(self, *, title: str, text: str) -> list[str]:
        """Return 3–5 bullet points capturing the article's key points.

        Implementations should return an empty list when summarization is
        impossible (e.g., empty input). They should NOT raise on transient
        failures the caller can't act on; instead, log and return [].
        """
        ...
