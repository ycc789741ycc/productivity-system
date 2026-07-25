"""vLLM-backed Summarizer.

vLLM's OpenAI-compatible server exposes the same chat-completions shape
as api.openai.com, so this reuses the OpenAI SDK client pointed at a
user-supplied ``base_url`` instead. Unlike Claude/OpenAI there is no
fixed model registry to fall back to — the model is whatever the
operator loaded onto their server, so the caller is expected to supply
one explicitly.
"""

from __future__ import annotations

import logging

from openai import APIError, AsyncOpenAI

from productivity_system.news.summarizer._prompt import (
    SYSTEM_PROMPT,
    build_user_prompt,
    parse_bullets,
)

logger = logging.getLogger(__name__)

_MAX_TOKENS = 600


class VLLMSummarizer:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str,
        model: str | None = None,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._client = client or AsyncOpenAI(api_key=api_key, base_url=base_url)
        self._model = model or "default"

    async def summarize(self, *, title: str, text: str) -> list[str]:
        if not text.strip():
            return []
        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                max_tokens=_MAX_TOKENS,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(title, text)},
                ],
            )
        except APIError as exc:
            logger.warning("vLLM summarize failed: %s", exc)
            return []
        choices = response.choices
        if not choices:
            return []
        content = choices[0].message.content or ""
        return parse_bullets(content)
