"""OpenAI-backed Summarizer using gpt-4o-mini for low-latency summaries."""

from __future__ import annotations

import logging

from openai import APIError, AsyncOpenAI

from productivity_system.news.summarizer._prompt import (
    SYSTEM_PROMPT,
    build_user_prompt,
    parse_bullets,
)
from productivity_system.news.summarizer.models import default_model_for

logger = logging.getLogger(__name__)

_MAX_TOKENS = 600


class OpenAISummarizer:
    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._client = client or AsyncOpenAI(api_key=api_key)
        self._model = model or default_model_for("openai") or "gpt-4o-mini"

    async def summarize(self, *, title: str, text: str) -> list[str]:
        if not text.strip():
            return []
        try:
            # ``max_completion_tokens`` is the current OpenAI parameter;
            # newer models reject the legacy ``max_tokens`` outright.
            response = await self._client.chat.completions.create(
                model=self._model,
                max_completion_tokens=_MAX_TOKENS,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(title, text)},
                ],
            )
        except APIError as exc:
            logger.warning("OpenAI summarize failed: %s", exc)
            return []
        choices = response.choices
        if not choices:
            return []
        content = choices[0].message.content or ""
        return parse_bullets(content)
