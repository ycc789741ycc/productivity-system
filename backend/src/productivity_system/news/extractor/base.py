"""ArticleExtractor Protocol.

Splitting extraction behind a Protocol keeps the pipeline independent of
any specific HTML parser, and lets unit tests substitute a deterministic
fake. The default implementation lives in ``readability.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class ExtractedArticle:
    title: str
    text: str
    excerpt: str | None
    published_at: datetime | None


class ArticleExtractor(Protocol):
    def extract(self, html: str, url: str) -> ExtractedArticle: ...
