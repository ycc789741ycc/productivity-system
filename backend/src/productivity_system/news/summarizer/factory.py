"""Build the configured Summarizer or fall back to the no-op.

Inputs come pre-resolved as a ``ResolvedAIConfig`` (provider + key) so
this module doesn't need to know whether the values came from the
process env, a per-user override, or a mix. Returning the null
implementation when the key is missing keeps the news pipeline runnable
in dev / CI without enforcing a particular provider; the router exposes
the *requested* provider to the client so the UI can show "summaries
disabled" when relevant.
"""

from __future__ import annotations

import logging

from productivity_system.news.summarizer.base import Summarizer
from productivity_system.news.summarizer.null import NullSummarizer
from productivity_system.user_settings.service import ResolvedAIConfig

logger = logging.getLogger(__name__)


def build_summarizer(config: ResolvedAIConfig) -> Summarizer:
    if config.provider == "none" or config.api_key is None:
        if config.provider != "none":
            logger.warning(
                "news_ai_provider=%s but no API key is configured; falling back to NullSummarizer",
                config.provider,
            )
        return NullSummarizer()
    if config.provider == "claude":
        # Imported lazily so the SDK isn't required when the provider is "none".
        from productivity_system.news.summarizer.claude import ClaudeSummarizer

        return ClaudeSummarizer(config.api_key.get_secret_value(), model=config.model)
    if config.provider == "openai":
        from productivity_system.news.summarizer.openai import OpenAISummarizer

        return OpenAISummarizer(config.api_key.get_secret_value(), model=config.model)
    if config.provider == "vllm":
        if not config.base_url:
            logger.warning(
                "news_ai_provider=vllm but no base URL is configured; "
                "falling back to NullSummarizer"
            )
            return NullSummarizer()
        from productivity_system.news.summarizer.vllm import VLLMSummarizer

        return VLLMSummarizer(
            config.api_key.get_secret_value(), base_url=config.base_url, model=config.model
        )
    return NullSummarizer()
