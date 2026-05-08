"""CRUD on news subscriptions and posts.

All operations are owner-scoped: a query that asks for a subscription
the current user does not own returns ``None`` (the router converts that
into a 404 — same convention as tickets to avoid leaking existence).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.news.models import NewsPost, NewsSubscription


class SubscriptionConflictError(ValueError):
    """Raised when (owner_id, source_url) is already taken."""


async def list_subscriptions(db: AsyncSession, owner_id: uuid.UUID) -> list[NewsSubscription]:
    rows = await db.execute(
        select(NewsSubscription)
        .where(NewsSubscription.owner_id == owner_id)
        .order_by(NewsSubscription.created_at.desc(), NewsSubscription.id.desc())
    )
    return list(rows.scalars().all())


async def get_subscription(
    db: AsyncSession, owner_id: uuid.UUID, subscription_id: uuid.UUID
) -> NewsSubscription | None:
    sub = await db.get(NewsSubscription, subscription_id)
    if sub is None or sub.owner_id != owner_id:
        return None
    return sub


async def create_subscription(
    db: AsyncSession,
    owner_id: uuid.UUID,
    *,
    name: str,
    source_url: str,
    max_articles: int = 20,
) -> NewsSubscription:
    sub = NewsSubscription(
        owner_id=owner_id,
        name=name,
        source_url=source_url,
        max_articles=max_articles,
    )
    db.add(sub)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise SubscriptionConflictError("subscription with this source URL already exists") from exc
    await db.refresh(sub)
    return sub


async def update_subscription(
    db: AsyncSession,
    sub: NewsSubscription,
    *,
    name: str | None = None,
    max_articles: int | None = None,
) -> NewsSubscription:
    if name is not None:
        sub.name = name
    if max_articles is not None:
        sub.max_articles = max_articles
    await db.flush()
    await db.refresh(sub)
    return sub


async def delete_subscription(db: AsyncSession, sub: NewsSubscription) -> None:
    await db.delete(sub)
    await db.flush()


async def list_posts(
    db: AsyncSession,
    subscription_id: uuid.UUID,
    *,
    limit: int = 100,
) -> list[NewsPost]:
    rows = await db.execute(
        select(NewsPost)
        .where(NewsPost.subscription_id == subscription_id)
        .order_by(NewsPost.fetched_at.desc(), NewsPost.id.desc())
        .limit(limit)
    )
    return list(rows.scalars().all())
