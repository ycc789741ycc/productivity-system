"""No-op summarizer used when no AI provider is configured.

Posts still get persisted (with empty bullet lists) so the user can see
what was discovered. The UI surfaces a notice that summaries are off.
"""

from __future__ import annotations


class NullSummarizer:
    async def summarize(self, *, title: str, text: str) -> list[str]:
        return []
