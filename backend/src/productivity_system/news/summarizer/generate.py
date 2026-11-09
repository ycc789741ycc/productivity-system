"""Free-form text generation for the cross-subscription digest.

The per-post Summarizer protocol returns a list of bullet strings; the
digest is open-ended prose, so we expose a separate ``generate_text``
helper rather than overloading that protocol. Errors are caught and
re-raised as ``DigestGenerationError`` so callers can surface a useful
message instead of a 500.
"""

from __future__ import annotations

import logging

from productivity_system.news.summarizer.models import (
    DEFAULT_MODEL_BY_PROVIDER,
    get_openai_chat_params,
)
from productivity_system.user_settings.service import ResolvedAIConfig

logger = logging.getLogger(__name__)

_MAX_TOKENS = 1500
_TIMEOUT_SECONDS = 30.0


class DigestGenerationError(Exception):
    """The provider rejected the request or no AI provider is available."""


async def generate_text(config: ResolvedAIConfig, *, system_prompt: str, user_prompt: str) -> str:
    if config.provider == "none" or config.api_key is None:
        raise DigestGenerationError(
            "AI summaries are disabled — configure a provider and API key in Settings."
        )
    api_key = config.api_key.get_secret_value()
    model = config.model
    try:
        if config.provider == "claude":
            return await _claude(api_key, model, system_prompt, user_prompt)
        if config.provider == "openai":
            return await _openai(api_key, model, system_prompt, user_prompt)
    except DigestGenerationError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface the message to the user
        logger.warning("digest generation failed: %s", exc)
        raise DigestGenerationError(f"Generation failed: {exc}") from exc
    raise DigestGenerationError(f"Unsupported provider: {config.provider}")


async def _claude(api_key: str, model: str | None, system: str, user: str) -> str:
    from anthropic import APIError, AsyncAnthropic

    client = AsyncAnthropic(api_key=api_key, timeout=_TIMEOUT_SECONDS)
    try:
        message = await client.messages.create(
            model=model or DEFAULT_MODEL_BY_PROVIDER["claude"],
            max_tokens=_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except APIError as exc:
        raise DigestGenerationError(f"Anthropic error: {exc}") from exc
    parts: list[str] = []
    for block in message.content:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", ""))
    return "".join(parts).strip()


async def _openai(api_key: str, model: str | None, system: str, user: str) -> str:
    from openai import APIError, AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key, timeout=_TIMEOUT_SECONDS)
    resolved_model = model or DEFAULT_MODEL_BY_PROVIDER["openai"]
    try:
        response = await client.chat.completions.create(
            model=resolved_model,
            **get_openai_chat_params(
                resolved_model, max_output_tokens=_MAX_TOKENS, temperature=0.3
            ),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
    except APIError as exc:
        raise DigestGenerationError(f"OpenAI error: {exc}") from exc
    if not response.choices:
        return ""
    return (response.choices[0].message.content or "").strip()
