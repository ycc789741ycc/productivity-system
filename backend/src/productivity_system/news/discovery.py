"""Discover article-like links inside the homepage HTML of a subscription.

Heuristic: look for anchors that live inside semantic content containers
(``<main>``, ``<article>``) or that wrap a heading element. Restrict to
the same registrable host as the source URL so we don't follow links to
share buttons on Twitter/Facebook/etc. Deduplicate by canonical URL.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup
from bs4.element import Tag


@dataclass(frozen=True)
class DiscoveredLink:
    url: str
    title: str


def _normalize(url: str) -> str:
    """Drop the URL fragment so '/post' and '/post#share' are the same key."""
    cleaned, _ = urldefrag(url)
    return cleaned


def _same_host(base_host: str, candidate: str) -> bool:
    candidate_host = urlparse(candidate).hostname
    if not candidate_host or not base_host:
        return False
    # Treat the base host and any subdomain of it as same-host (e.g., a blog
    # whose homepage is example.com may link articles at blog.example.com).
    return candidate_host == base_host or candidate_host.endswith("." + base_host)


def _anchor_title(anchor: Tag) -> str:
    """Best-effort article title from the anchor.

    Prefer text inside a heading child (often the article title), fall
    back to the anchor's full text.
    """
    for heading in anchor.find_all(["h1", "h2", "h3", "h4"], limit=1):
        text: str = heading.get_text(strip=True)
        if text:
            return text
    fallback: str = anchor.get_text(strip=True)
    return fallback


def discover_article_links(html: str, source_url: str, *, max_links: int) -> list[DiscoveredLink]:
    """Return up to `max_links` plausible article links from the homepage."""
    soup = BeautifulSoup(html, "lxml")
    base_host = urlparse(source_url).hostname or ""

    # Anchors inside semantic containers, or whose first child is a heading.
    candidate_anchors: list[Tag] = []
    seen_anchors: set[int] = set()
    for container in soup.find_all(["main", "article"]):
        if not isinstance(container, Tag):
            continue
        for anchor in container.find_all("a", href=True):
            if id(anchor) in seen_anchors:
                continue
            seen_anchors.add(id(anchor))
            candidate_anchors.append(anchor)
    for heading in soup.find_all(["h1", "h2", "h3"]):
        if not isinstance(heading, Tag):
            continue
        anchor = heading.find("a", href=True)
        if isinstance(anchor, Tag) and id(anchor) not in seen_anchors:
            seen_anchors.add(id(anchor))
            candidate_anchors.append(anchor)

    seen_urls: set[str] = set()
    out: list[DiscoveredLink] = []
    for anchor in candidate_anchors:
        href = anchor.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        absolute = _normalize(urljoin(source_url, href.strip()))
        if absolute == _normalize(source_url):
            continue
        scheme = urlparse(absolute).scheme
        if scheme not in {"http", "https"}:
            continue
        if not _same_host(base_host, absolute):
            continue
        if absolute in seen_urls:
            continue
        seen_urls.add(absolute)
        title = _anchor_title(anchor) or absolute
        out.append(DiscoveredLink(url=absolute, title=title[:500]))
        if len(out) >= max_links:
            break
    return out
