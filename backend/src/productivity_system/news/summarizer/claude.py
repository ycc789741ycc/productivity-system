"""Anthropic Claude-backed Summarizer.

Uses claude-haiku-4-5 for low-latency, low-cost summarization. The system
prompt is marked for prompt caching so repeated calls inside the 5-minute
TTL window only pay for the small per-article delta.
"""

from __future__ import annotations

import logging

from anthropic import APIError, AsyncAnthropic

from productivity_system.news.summarizer._prompt import (
    SYSTEM_PROMPT,
    build_user_prompt,
    parse_bullets,
)
from productivity_system.news.summarizer.models import default_model_for

logger = logging.getLogger(__name__)

_MAX_TOKENS = 600


class ClaudeSummarizer:
    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        client: AsyncAnthropic | None = None,
    ) -> None:
        self._client = client or AsyncAnthropic(api_key=api_key)
        self._model = model or default_model_for("claude") or "claude-haiku-4-5"

    async def summarize(self, *, title: str, text: str) -> list[str]:
        if not text.strip():
            return []
        try:
            message = await self._client.messages.create(
                model=self._model,
                max_tokens=_MAX_TOKENS,
                system=[
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": build_user_prompt(title, text)}],
            )
        except APIError as exc:
            logger.warning("Anthropic summarize failed: %s", exc)
            return []
        # The response content is a list of blocks; we asked for text-only.
        parts: list[str] = []
        for block in message.content:
            if getattr(block, "type", None) == "text":
                parts.append(getattr(block, "text", ""))
        return parse_bullets("".join(parts))
