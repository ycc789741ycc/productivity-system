"""ArticleExtractor backed by readability-lxml.

readability-lxml is a port of Mozilla's Readability heuristic: given a
page's HTML it picks the DOM subtree most likely to be the article and
discards nav/footer/ads. We then strip remaining HTML to plain text.
"""

from __future__ import annotations

from bs4 import BeautifulSoup
from readability import Document

from productivity_system.news.extractor.base import ExtractedArticle

_EXCERPT_CHARS = 280
_MAX_TEXT_CHARS = 30_000


class ReadabilityArticleExtractor:
    """Concrete extractor — satisfies ``ArticleExtractor`` structurally."""

    def extract(self, html: str, url: str) -> ExtractedArticle:
        try:
            doc = Document(html)
            title = (doc.short_title() or "").strip()
            content_html = doc.summary(html_partial=True)
        except Exception:  # noqa: BLE001 - readability raises bare Exception
            title = ""
            content_html = html

        soup = BeautifulSoup(content_html, "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        if len(text) > _MAX_TEXT_CHARS:
            text = text[:_MAX_TEXT_CHARS]

        if not title:
            # readability dropped the title; pull <title> directly as a fallback.
            full = BeautifulSoup(html, "lxml")
            title_tag = full.find("title")
            if title_tag is not None:
                title = title_tag.get_text(strip=True)
        if not title:
            title = url

        excerpt: str | None = None
        if text:
            excerpt = text[:_EXCERPT_CHARS]
            if len(text) > _EXCERPT_CHARS:
                excerpt = excerpt.rstrip() + "…"

        # Reliable date extraction from arbitrary HTML is its own can of
        # worms; we leave published_at to the database default for now.
        return ExtractedArticle(title=title[:500], text=text, excerpt=excerpt, published_at=None)
