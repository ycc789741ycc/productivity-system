"""OpenAI-backed Summarizer; defaults to the registry's OpenAI model."""

from __future__ import annotations

import logging

from openai import APIError, AsyncOpenAI

from productivity_system.news.summarizer._prompt import (
    SYSTEM_PROMPT,
    build_user_prompt,
    parse_bullets,
)
from productivity_system.news.summarizer.models import (
    DEFAULT_MODEL_BY_PROVIDER,
    get_openai_chat_params,
)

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
        self._model = model or DEFAULT_MODEL_BY_PROVIDER["openai"]

    async def summarize(self, *, title: str, text: str) -> list[str]:
        if not text.strip():
            return []
        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                **get_openai_chat_params(
                    self._model, max_output_tokens=_MAX_TOKENS, temperature=0.2
                ),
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
