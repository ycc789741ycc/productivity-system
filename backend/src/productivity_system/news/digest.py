"""Cross-subscription digest service.

Gathers the most-recent posts across all of a user's subscriptions,
asks the AI provider to synthesize them under the user's prompt (or
the built-in default), and persists the result as the user's latest
``NewsDigest``. The summarizer's bullets-per-post pipeline is unrelated;
this module talks to a different free-form generation helper.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.config import Settings
from productivity_system.news.models import NewsDigest, NewsPost, NewsSubscription
from productivity_system.news.summarizer.generate import (
    DigestGenerationError,
    generate_text,
)
from productivity_system.user_settings.service import (
    ResolvedAIConfig,
    get_or_none,
    resolve_ai_config,
)

# How many of the user's most-recent posts (across all subscriptions) we
# include in the prompt. Capped to keep the AI input bounded; with
# typical bullets-per-post sizes 30 fits comfortably under most context
# limits with the system prompt + per-post header overhead.
DIGEST_INPUT_LIMIT = 30

DEFAULT_PROMPT = (
    "You are summarizing recent technology news for a personal reader.\n\n"
    "Based on the posts below, identify the key technology trends and their "
    "future applications. Focus on emerging patterns, notable breakthroughs, "
    "and what they suggest about the next 1-3 years. Be specific — name "
    "technologies, companies, and papers when they appear in the input. "
    "Connect related stories rather than summarizing each post in isolation.\n\n"
    "Output: 4-7 short paragraphs of plain prose. No bullet points, no "
    "headings, no JSON. Each paragraph should focus on one trend or theme."
)


class NoSubscribedPostsError(DigestGenerationError):
    """Raised when the user has no recent posts to digest."""


@dataclass(frozen=True)
class _DigestSource:
    title: str
    subscription_name: str
    fetched_at: datetime
    bullets: list[str]
    excerpt: str | None


async def _recent_posts(
    db: AsyncSession, user_id: uuid.UUID, *, limit: int
) -> list[_DigestSource]:
    """Return up to ``limit`` of the user's most-recent posts joined with
    their subscription's name. Order is fetched_at desc so the digest
    sees the freshest items first when the prompt budget is tight."""
    stmt = (
        select(NewsPost, NewsSubscription.name)
        .join(NewsSubscription, NewsPost.subscription_id == NewsSubscription.id)
        .where(NewsSubscription.owner_id == user_id)
        .order_by(NewsPost.fetched_at.desc(), NewsPost.id.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [
        _DigestSource(
            title=post.title,
            subscription_name=name,
            fetched_at=post.fetched_at,
            bullets=list(post.summary_bullets),
            excerpt=post.excerpt,
        )
        for post, name in rows
    ]


def _format_user_prompt(sources: list[_DigestSource]) -> str:
    """Render the post list into the user-message body. Prefer the AI's
    own bullet summaries when present (they're already condensed); fall
    back to the truncated excerpt otherwise."""
    lines: list[str] = ["Recent posts:\n"]
    for index, source in enumerate(sources, start=1):
        when = source.fetched_at.date().isoformat()
        lines.append(f"{index}. [{source.subscription_name} · {when}] {source.title}")
        if source.bullets:
            for bullet in source.bullets:
                lines.append(f"   - {bullet}")
        elif source.excerpt:
            lines.append(f"   {source.excerpt}")
        lines.append("")
    return "\n".join(lines).strip()


async def get_digest(db: AsyncSession, user_id: uuid.UUID) -> NewsDigest | None:
    return await db.get(NewsDigest, user_id)


async def generate_digest(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
) -> NewsDigest:
    """Build a fresh digest, persist it, and return the row."""
    sources = await _recent_posts(db, user_id, limit=DIGEST_INPUT_LIMIT)
    if not sources:
        raise NoSubscribedPostsError(
            "No posts to digest yet. Add a subscription and refresh it first."
        )

    user_settings_row = await get_or_none(db, user_id)
    ai_config: ResolvedAIConfig = resolve_ai_config(settings, user_settings_row)
    system_prompt = (
        user_settings_row.digest_prompt
        if user_settings_row is not None and user_settings_row.digest_prompt
        else DEFAULT_PROMPT
    )
    content = await generate_text(
        ai_config,
        system_prompt=system_prompt,
        user_prompt=_format_user_prompt(sources),
    )
    if not content:
        raise DigestGenerationError("Provider returned an empty response.")

    existing = await db.get(NewsDigest, user_id)
    if existing is None:
        digest = NewsDigest(
            user_id=user_id, content=content, generated_at=datetime.now(UTC)
        )
        db.add(digest)
    else:
        existing.content = content
        existing.generated_at = datetime.now(UTC)
        digest = existing
    await db.flush()
    await db.refresh(digest)
    return digest
