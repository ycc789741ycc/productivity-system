"""In-process APScheduler for daily subscription fetches.

One job per subscription. Jobs are registered/unregistered as
subscriptions are created/deleted. On app startup, ``register_existing``
re-creates jobs for every subscription in the database — the scheduler
is stateless across restarts; the database is the source of truth.

NOTE: Single-instance assumption. AsyncIOScheduler runs in-process so
multiple replicas would each fire their own copy of the job, producing
duplicate fetches. Acceptable for the single-user local deployment this
project targets; revisit if we ever scale beyond one backend pod.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from productivity_system.config import Settings
from productivity_system.news.extractor import (
    ArticleExtractor,
    ReadabilityArticleExtractor,
)
from productivity_system.news.fetcher import SafeFetcher
from productivity_system.news.models import NewsSubscription
from productivity_system.news.pipeline import run_subscription_fetch
from productivity_system.news.summarizer import Summarizer, build_summarizer

logger = logging.getLogger(__name__)

# Stagger the very first run by a small offset so a brand-new subscription
# fetches "soon" without piling up against other startup work.
_INITIAL_DELAY_SECONDS = 15


class NewsScheduler:
    """Owns the AsyncIOScheduler and the per-subscription job lifecycle."""

    def __init__(
        self,
        *,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        extractor: ArticleExtractor | None = None,
        summarizer: Summarizer | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._extractor = extractor or ReadabilityArticleExtractor()
        self._summarizer = summarizer or build_summarizer(settings)
        self._scheduler = AsyncIOScheduler(timezone="UTC")
        self._started = False

    @property
    def started(self) -> bool:
        return self._started

    async def start(self) -> None:
        if self._started:
            return
        self._scheduler.start()
        self._started = True

    async def shutdown(self) -> None:
        if not self._started:
            return
        self._scheduler.shutdown(wait=False)
        self._started = False

    @staticmethod
    def _job_id(subscription_id: uuid.UUID) -> str:
        return f"news-sub:{subscription_id}"

    def register_subscription(self, subscription_id: uuid.UUID) -> None:
        if not self._started:
            return
        job_id = self._job_id(subscription_id)
        next_run = datetime.now(UTC) + timedelta(seconds=_INITIAL_DELAY_SECONDS)
        self._scheduler.add_job(
            self._run_job,
            trigger=IntervalTrigger(hours=self._settings.news_fetch_interval_hours),
            id=job_id,
            args=(subscription_id,),
            next_run_time=next_run,
            replace_existing=True,
            misfire_grace_time=3600,
            coalesce=True,
            max_instances=1,
        )
        logger.info("scheduled news fetch job %s", job_id)

    def unregister_subscription(self, subscription_id: uuid.UUID) -> None:
        if not self._started:
            return
        job_id = self._job_id(subscription_id)
        if self._scheduler.get_job(job_id) is not None:
            self._scheduler.remove_job(job_id)

    async def register_existing(self) -> None:
        """Walk the table and (re)create a job for every subscription."""
        async with self._session_factory() as session:
            rows = await session.execute(select(NewsSubscription.id))
            ids = [row[0] for row in rows]
        for sub_id in ids:
            self.register_subscription(sub_id)

    async def _run_job(self, subscription_id: uuid.UUID) -> None:
        async with (
            self._session_factory() as session,
            SafeFetcher(
                timeout_seconds=self._settings.news_http_timeout_seconds,
                max_bytes=self._settings.news_http_max_bytes,
            ) as fetcher,
        ):
            outcome = await run_subscription_fetch(
                session,
                subscription_id=subscription_id,
                fetcher=fetcher,
                extractor=self._extractor,
                summarizer=self._summarizer,
                max_articles=self._settings.news_fetch_max_articles,
                concurrency=self._settings.news_fetch_concurrency,
            )
        if outcome.error:
            logger.warning("news fetch for %s failed: %s", subscription_id, outcome.error)
        else:
            logger.info(
                "news fetch for %s: +%d new posts (%d skipped)",
                subscription_id,
                outcome.new_post_count,
                outcome.skipped_count,
            )
