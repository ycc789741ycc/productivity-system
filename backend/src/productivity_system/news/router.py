from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session
from productivity_system.news.digest import (
    DEFAULT_PROMPT,
    NoSubscribedPostsError,
    generate_digest,
    get_digest,
)
from productivity_system.news.extractor import ArticleExtractor, ReadabilityArticleExtractor
from productivity_system.news.fetcher import SafeFetcher
from productivity_system.news.pipeline import run_subscription_fetch
from productivity_system.news.scheduler import NewsScheduler
from productivity_system.news.schemas import (
    DigestRead,
    PostRead,
    RefreshResponse,
    SubscriptionCreate,
    SubscriptionDetailResponse,
    SubscriptionListResponse,
    SubscriptionRead,
    SubscriptionUpdate,
)
from productivity_system.news.service import (
    SubscriptionConflictError,
    create_subscription,
    delete_subscription,
    get_subscription,
    list_posts,
    list_subscriptions,
    update_subscription,
)
from productivity_system.news.summarizer import Summarizer, build_summarizer
from productivity_system.news.summarizer.generate import DigestGenerationError
from productivity_system.user_settings.service import get_or_none, resolve_ai_config

router = APIRouter(prefix="/news", tags=["news"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_news_scheduler(request: Request) -> NewsScheduler | None:
    """Resolve the scheduler from app.state. Returns None when disabled."""
    return getattr(request.app.state, "news_scheduler", None)


SchedulerDep = Annotated[NewsScheduler | None, Depends(get_news_scheduler)]


async def _effective_ai_status(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> tuple[str, str | None]:
    """Run the same env+user-override resolution the Settings page uses,
    so the AI status the News pages display matches what's actually
    going to run in the pipeline. Returns (provider, model)."""
    user_settings_row = await get_or_none(db, user_id)
    config = resolve_ai_config(settings, user_settings_row)
    return config.provider, config.model


@router.get("/subscriptions", response_model=SubscriptionListResponse)
async def list_subscriptions_endpoint(
    db: DbDep, current_user: UserDep, settings: SettingsDep
) -> SubscriptionListResponse:
    subs = await list_subscriptions(db, current_user.id)
    provider, model = await _effective_ai_status(db, settings, current_user.id)
    return SubscriptionListResponse(
        items=[SubscriptionRead.model_validate(s) for s in subs],
        ai_provider=provider,
        ai_model=model,
    )


@router.post(
    "/subscriptions",
    response_model=SubscriptionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_subscription_endpoint(
    payload: SubscriptionCreate,
    db: DbDep,
    current_user: UserDep,
    scheduler: SchedulerDep,
) -> SubscriptionRead:
    try:
        sub = await create_subscription(
            db,
            current_user.id,
            name=payload.name,
            source_url=str(payload.source_url),
            max_articles=payload.max_articles,
        )
    except SubscriptionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if scheduler is not None:
        scheduler.register_subscription(sub.id)
    return SubscriptionRead.model_validate(sub)


@router.get("/subscriptions/{subscription_id}", response_model=SubscriptionDetailResponse)
async def get_subscription_endpoint(
    subscription_id: uuid.UUID,
    db: DbDep,
    current_user: UserDep,
    settings: SettingsDep,
) -> SubscriptionDetailResponse:
    sub = await get_subscription(db, current_user.id, subscription_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    posts = await list_posts(db, subscription_id)
    provider, model = await _effective_ai_status(db, settings, current_user.id)
    return SubscriptionDetailResponse(
        subscription=SubscriptionRead.model_validate(sub),
        posts=[PostRead.model_validate(p) for p in posts],
        ai_provider=provider,
        ai_model=model,
    )


@router.patch(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionRead,
)
async def patch_subscription_endpoint(
    subscription_id: uuid.UUID,
    payload: SubscriptionUpdate,
    db: DbDep,
    current_user: UserDep,
) -> SubscriptionRead:
    sub = await get_subscription(db, current_user.id, subscription_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    data = payload.model_dump(exclude_unset=True)
    sub = await update_subscription(
        db,
        sub,
        name=data.get("name"),
        max_articles=data.get("max_articles"),
    )
    return SubscriptionRead.model_validate(sub)


@router.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription_endpoint(
    subscription_id: uuid.UUID,
    db: DbDep,
    current_user: UserDep,
    scheduler: SchedulerDep,
) -> None:
    sub = await get_subscription(db, current_user.id, subscription_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    await delete_subscription(db, sub)
    if scheduler is not None:
        scheduler.unregister_subscription(subscription_id)


@router.post("/subscriptions/{subscription_id}/refresh", response_model=RefreshResponse)
async def refresh_subscription_endpoint(
    subscription_id: uuid.UUID,
    db: DbDep,
    current_user: UserDep,
    settings: SettingsDep,
) -> RefreshResponse:
    """Run a fetch cycle synchronously and return the outcome.

    Building the fetcher and summarizer per-request is intentional: we
    don't share an httpx.AsyncClient with the scheduler's long-lived
    one, and the summarizer instances are cheap to construct.
    """
    sub = await get_subscription(db, current_user.id, subscription_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")

    user_settings_row = await get_or_none(db, current_user.id)
    ai_config = resolve_ai_config(settings, user_settings_row)
    extractor: ArticleExtractor = ReadabilityArticleExtractor()
    summarizer: Summarizer = build_summarizer(ai_config)
    async with SafeFetcher(
        timeout_seconds=settings.news_http_timeout_seconds,
        max_bytes=settings.news_http_max_bytes,
    ) as fetcher:
        outcome = await run_subscription_fetch(
            db,
            subscription_id=subscription_id,
            fetcher=fetcher,
            extractor=extractor,
            summarizer=summarizer,
            concurrency=settings.news_fetch_concurrency,
        )
    return RefreshResponse(
        subscription_id=outcome.subscription_id,
        new_post_count=outcome.new_post_count,
        skipped_count=outcome.skipped_count,
        error=outcome.error,
    )


def _digest_to_read(
    user_settings_digest_prompt: str | None,
    content: str,
    generated_at: datetime,
) -> DigestRead:
    is_default = not user_settings_digest_prompt
    return DigestRead(
        content=content,
        generated_at=generated_at,
        prompt=user_settings_digest_prompt or DEFAULT_PROMPT,
        is_default_prompt=is_default,
    )


@router.get("/digest", response_model=DigestRead | None)
async def get_digest_endpoint(
    db: DbDep, current_user: UserDep
) -> DigestRead | None:
    digest = await get_digest(db, current_user.id)
    if digest is None:
        return None
    user_settings_row = await get_or_none(db, current_user.id)
    return _digest_to_read(
        user_settings_row.digest_prompt if user_settings_row else None,
        digest.content,
        digest.generated_at,
    )


@router.post("/digest", response_model=DigestRead)
async def generate_digest_endpoint(
    db: DbDep, current_user: UserDep, settings: SettingsDep
) -> DigestRead:
    try:
        digest = await generate_digest(db, settings, current_user.id)
    except NoSubscribedPostsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except DigestGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc
    user_settings_row = await get_or_none(db, current_user.id)
    return _digest_to_read(
        user_settings_row.digest_prompt if user_settings_row else None,
        digest.content,
        digest.generated_at,
    )


@router.get("/digest/default-prompt", response_model=str)
async def get_default_digest_prompt() -> str:
    """Expose the built-in default so the UI can show it in the editor
    placeholder and as a 'reset to default' button."""
    return DEFAULT_PROMPT
