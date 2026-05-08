"""Build the configured Summarizer or fall back to the no-op.

Returning the null implementation when keys are missing keeps the news
pipeline runnable in dev / CI without enforcing a particular provider.
The router exposes ``news_ai_provider`` to the client so the UI can show
"summaries disabled" when relevant.
"""

from __future__ import annotations

import logging

from productivity_system.config import Settings
from productivity_system.news.summarizer.base import Summarizer
from productivity_system.news.summarizer.null import NullSummarizer

logger = logging.getLogger(__name__)


def build_summarizer(settings: Settings) -> Summarizer:
    provider = settings.news_ai_provider
    if provider == "claude":
        if settings.anthropic_api_key is None:
            logger.warning(
                "news_ai_provider=claude but ANTHROPIC_API_KEY is not set; "
                "falling back to NullSummarizer"
            )
            return NullSummarizer()
        # Imported lazily so the SDK isn't required when the provider is "none".
        from productivity_system.news.summarizer.claude import ClaudeSummarizer

        return ClaudeSummarizer(settings.anthropic_api_key.get_secret_value())
    if provider == "openai":
        if settings.openai_api_key is None:
            logger.warning(
                "news_ai_provider=openai but OPENAI_API_KEY is not set; "
                "falling back to NullSummarizer"
            )
            return NullSummarizer()
        from productivity_system.news.summarizer.openai import OpenAISummarizer

        return OpenAISummarizer(settings.openai_api_key.get_secret_value())
    return NullSummarizer()
