from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from productivity_system.db import Base


class NewsSubscription(Base):
    """A user-owned subscription to a website URL.

    One row per (owner, source_url). A daily fetch reads `source_url`,
    discovers new article links, and writes them as `NewsPost` rows.
    """

    __tablename__ = "news_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    # Top-K cap on how many of the most-recent articles to keep per fetch
    # for this subscription. Defaults to 20 to match the original global
    # cap; users can tune it down on noisier feeds or up to 200.
    max_articles: Mapped[int] = mapped_column(
        Integer, nullable=False, default=20, server_default="20"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Set on every successful fetch, regardless of whether new posts were
    # found. Used by the scheduler to know when each subscription is due.
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Surfaced in the UI when the most recent fetch failed; cleared on the
    # next success so stale errors don't linger.
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    posts: Mapped[list[NewsPost]] = relationship(
        back_populates="subscription",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "source_url", name="uq_news_sub_owner_source"),
        Index("ix_news_sub_owner_created", "owner_id", "created_at", "id"),
    )


class NewsPost(Base):
    """A single article discovered under a subscription.

    Uniqueness is on (subscription_id, url) — that's the dedup key driving
    the "only process unseen URLs" rule. Summary bullets are stored as a
    JSONB array of strings; an empty array means summarization was skipped
    or has not yet run for this post.
    """

    __tablename__ = "news_posts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("news_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_bullets: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    subscription: Mapped[NewsSubscription] = relationship(back_populates="posts")

    __table_args__ = (
        UniqueConstraint("subscription_id", "url", name="uq_news_post_sub_url"),
        Index("ix_news_post_sub_fetched", "subscription_id", "fetched_at", "id"),
    )


class NewsDigest(Base):
    """A free-form AI-generated summary across all of a user's subscriptions.

    One row per user (the latest digest). Regenerating overwrites it.
    Content is plain prose (NOT bullets) shaped by the user's prompt
    (or the built-in default focused on tech trends).
    """

    __tablename__ = "news_digests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
