"""Orchestrate one fetch cycle for a single subscription.

Steps, all async:
  1. Load subscription, list URLs already seen for it.
  2. Fetch the homepage (SSRF-guarded).
  3. Discover article-like links, drop the seen ones.
  4. For each new link (bounded concurrency): fetch the article, extract
     main content, summarize, build a NewsPost row.
  5. Persist new posts in one transaction. Update last_fetched_at;
     clear last_error on success or store the message on failure.

Per-article failures are isolated: one bad URL doesn't fail the cycle.
The whole cycle only fails if the homepage fetch itself errors.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.news.discovery import DiscoveredLink, discover_article_links
from productivity_system.news.errors import FetchError
from productivity_system.news.extractor import ArticleExtractor
from productivity_system.news.fetcher import SafeFetcher
from productivity_system.news.models import NewsPost, NewsSubscription
from productivity_system.news.summarizer import Summarizer

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FetchOutcome:
    subscription_id: uuid.UUID
    new_post_count: int
    skipped_count: int
    error: str | None


async def _process_link(
    link: DiscoveredLink,
    *,
    subscription_id: uuid.UUID,
    fetcher: SafeFetcher,
    extractor: ArticleExtractor,
    summarizer: Summarizer,
    semaphore: asyncio.Semaphore,
) -> NewsPost | None:
    async with semaphore:
        try:
            article_response = await fetcher.fetch(link.url)
        except FetchError as exc:
            logger.info("skipping %s: %s", link.url, exc)
            return None
        except Exception:  # noqa: BLE001 - one bad article must not kill the cycle
            logger.exception("unexpected error fetching %s", link.url)
            return None

        try:
            html = article_response.body.decode(errors="replace")
            extracted = extractor.extract(html, link.url)
        except Exception:  # noqa: BLE001
            logger.exception("extractor failed for %s", link.url)
            return None

        try:
            bullets = await summarizer.summarize(title=extracted.title, text=extracted.text)
        except Exception:  # noqa: BLE001
            logger.exception("summarizer failed for %s", link.url)
            bullets = []

    return NewsPost(
        subscription_id=subscription_id,
        url=link.url,
        title=extracted.title or link.title or link.url,
        excerpt=extracted.excerpt,
        summary_bullets=bullets,
        published_at=extracted.published_at,
    )


async def run_subscription_fetch(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    fetcher: SafeFetcher,
    extractor: ArticleExtractor,
    summarizer: Summarizer,
    concurrency: int,
) -> FetchOutcome:
    """Run one fetch cycle. Commits its own writes.

    The article-discovery cap (top-K most-recent links) comes from
    ``subscription.max_articles`` so each user can tune it per source.
    """
    sub = await db.get(NewsSubscription, subscription_id)
    if sub is None:
        return FetchOutcome(subscription_id, 0, 0, "subscription missing")
    max_articles = sub.max_articles

    # Fetch the homepage; an error here is the only thing that fails the cycle.
    try:
        home_response = await fetcher.fetch(sub.source_url)
    except Exception as exc:  # noqa: BLE001 - exposed as last_error
        message = f"{type(exc).__name__}: {exc}"
        logger.warning("homepage fetch failed for %s: %s", sub.source_url, message)
        sub.last_error = message[:1000]
        sub.last_fetched_at = datetime.now(UTC)
        await db.commit()
        return FetchOutcome(subscription_id, 0, 0, message)

    home_html = home_response.body.decode(errors="replace")
    candidates = discover_article_links(home_html, sub.source_url, max_links=max_articles)
    if not candidates:
        sub.last_fetched_at = datetime.now(UTC)
        sub.last_error = None
        await db.commit()
        return FetchOutcome(subscription_id, 0, 0, None)

    # Diff against URLs already persisted for this subscription.
    seen_rows = await db.execute(
        select(NewsPost.url).where(NewsPost.subscription_id == subscription_id)
    )
    seen_urls = {row[0] for row in seen_rows}
    new_links = [link for link in candidates if link.url not in seen_urls]
    skipped = len(candidates) - len(new_links)

    semaphore = asyncio.Semaphore(concurrency)
    tasks = [
        _process_link(
            link,
            subscription_id=subscription_id,
            fetcher=fetcher,
            extractor=extractor,
            summarizer=summarizer,
            semaphore=semaphore,
        )
        for link in new_links
    ]
    results = await asyncio.gather(*tasks)

    new_posts = 0
    for post in results:
        if post is None:
            continue
        db.add(post)
        new_posts += 1

    sub.last_fetched_at = datetime.now(UTC)
    sub.last_error = None
    await db.commit()
    return FetchOutcome(subscription_id, new_posts, skipped, None)
