"""Generate a flashcard answer from its front prompt using the user's AI config.

Reuses the existing ``ResolvedAIConfig`` (provider + api_key + model)
that the news summarizer already plumbs through ``user_settings``. The
news pipeline swallows transient failures because summaries are
incidental to the article; here the call is interactive (the user
clicked a button), so failures are raised as ``AnswerGenerationError``
for the router to translate into a 4xx with a clear message.

The system prompt is kept tight — flashcards work best with terse,
self-contained answers; we explicitly tell the model not to restate
the prompt or add markdown chrome.
"""

from __future__ import annotations

import logging

from anthropic import APIError as AnthropicAPIError
from anthropic import AsyncAnthropic
from openai import APIError as OpenAIAPIError
from openai import AsyncOpenAI

from productivity_system.news.summarizer.models import default_model_for
from productivity_system.user_settings.service import ResolvedAIConfig

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a study assistant helping a user build spaced-repetition flashcards. "
    "Given the text on the FRONT of a flashcard, produce the BACK: a clear, "
    "concise answer the user can quiz themselves against. Aim for 1-3 short "
    "sentences, or a short list when the answer is naturally enumerable. "
    "Do not restate the question. Do not add commentary, preamble, or "
    "Markdown headers. Output only the answer text."
)

# Plenty for any reasonable flashcard answer; keeps cost bounded.
_MAX_TOKENS = 500
# Mirrors the FlashcardCreate schema cap so an oversize prompt is
# rejected at the boundary, not silently truncated.
MAX_FRONT_LEN = 500


class AnswerGenerationError(RuntimeError):
    """Domain error — the router maps this to a 4xx with the message."""


async def generate_answer(config: ResolvedAIConfig, front: str) -> str:
    prompt = front.strip()
    if not prompt:
        raise AnswerGenerationError("Front cannot be empty.")
    if len(prompt) > MAX_FRONT_LEN:
        raise AnswerGenerationError(f"Front must be {MAX_FRONT_LEN} characters or fewer.")
    if config.provider == "none" or config.api_key is None:
        raise AnswerGenerationError(
            "AI is not configured. Set a provider and API key in Settings to enable this."
        )
    if config.provider == "claude":
        return await _generate_claude(config, prompt)
    if config.provider == "openai":
        return await _generate_openai(config, prompt)
    if config.provider == "vllm":
        return await _generate_vllm(config, prompt)
    raise AnswerGenerationError(f"Unsupported provider: {config.provider}")


async def _generate_claude(config: ResolvedAIConfig, front: str) -> str:
    assert config.api_key is not None  # narrowed by caller  # noqa: S101
    model = config.model or default_model_for("claude") or "claude-haiku-4-5"
    client = AsyncAnthropic(api_key=config.api_key.get_secret_value())
    try:
        message = await client.messages.create(
            model=model,
            max_tokens=_MAX_TOKENS,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": front}],
        )
    except AnthropicAPIError as exc:
        logger.warning("flashcards answer-gen (claude) failed: %s", exc)
        raise AnswerGenerationError(
            "Could not reach Anthropic. Check your API key in Settings."
        ) from exc
    parts: list[str] = []
    for block in message.content:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", ""))
    text = "".join(parts).strip()
    if not text:
        raise AnswerGenerationError("AI returned an empty answer. Try again.")
    return text


async def _generate_openai(config: ResolvedAIConfig, front: str) -> str:
    assert config.api_key is not None  # narrowed by caller  # noqa: S101
    model = config.model or default_model_for("openai") or "gpt-4o-mini"
    client = AsyncOpenAI(api_key=config.api_key.get_secret_value())
    try:
        # ``max_completion_tokens`` is the current OpenAI parameter; newer
        # models reject the legacy ``max_tokens`` outright. The current
        # SDK forwards this to all models that accept it.
        response = await client.chat.completions.create(
            model=model,
            max_completion_tokens=_MAX_TOKENS,
            temperature=0.3,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": front},
            ],
        )
    except OpenAIAPIError as exc:
        logger.warning("flashcards answer-gen (openai) failed: %s", exc)
        raise AnswerGenerationError(
            "Could not reach OpenAI. Check your API key in Settings."
        ) from exc
    choices = response.choices
    if not choices:
        raise AnswerGenerationError("AI returned no choices. Try again.")
    text = (choices[0].message.content or "").strip()
    if not text:
        raise AnswerGenerationError("AI returned an empty answer. Try again.")
    return text


async def _generate_vllm(config: ResolvedAIConfig, front: str) -> str:
    assert config.api_key is not None  # narrowed by caller  # noqa: S101
    if not config.base_url:
        raise AnswerGenerationError("No vLLM base URL is configured. Set one in Settings.")
    model = config.model or "default"
    client = AsyncOpenAI(api_key=config.api_key.get_secret_value(), base_url=config.base_url)
    try:
        response = await client.chat.completions.create(
            model=model,
            max_tokens=_MAX_TOKENS,
            temperature=0.3,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": front},
            ],
        )
    except OpenAIAPIError as exc:
        logger.warning("flashcards answer-gen (vllm) failed: %s", exc)
        raise AnswerGenerationError(
            "Could not reach the vLLM server. Check your base URL in Settings."
        ) from exc
    choices = response.choices
    if not choices:
        raise AnswerGenerationError("AI returned no choices. Try again.")
    text = (choices[0].message.content or "").strip()
    if not text:
        raise AnswerGenerationError("AI returned an empty answer. Try again.")
    return text
