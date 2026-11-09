from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session
from productivity_system.news.summarizer.validate import validate_credentials
from productivity_system.user_settings.schemas import (
    ProviderModelsRead,
    ProviderModelsRequest,
    UserSettingsRead,
    UserSettingsUpdate,
)
from productivity_system.user_settings.service import (
    get_provider_models_view,
    get_settings_view,
    resolve_ai_config,
    upsert_settings,
)

router = APIRouter(prefix="/user/settings", tags=["user-settings"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
UserDep = Annotated[User, Depends(get_current_user)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=UserSettingsRead)
async def get_user_settings(
    db: DbDep, current_user: UserDep, settings: SettingsDep
) -> UserSettingsRead:
    return await get_settings_view(db, settings, current_user.id)


@router.patch("", response_model=UserSettingsRead)
async def update_user_settings(
    payload: UserSettingsUpdate,
    db: DbDep,
    current_user: UserDep,
    settings: SettingsDep,
) -> UserSettingsRead:
    """Apply user-supplied settings, validate the resulting credential
    against the provider's API when credentials may have changed, and
    only commit if it works.

    Validation order:
      1. Apply payload to the in-memory settings row (still inside the
         request transaction — nothing has been committed yet).
      2. Resolve the prospective ``ResolvedAIConfig`` from env + new row.
      3. If the payload touched provider, api_key, or base_url AND the
         effective provider is not ``"none"`` AND a key is in place, hit
         the provider's models endpoint with that key.
      4. On failure: raise HTTPException → ``get_session`` rolls back.
      5. On success: return the updated view; ``get_session`` commits.

    Pure model-only changes skip validation: the key was already
    authenticated when it was first stored, and the model field doesn't
    affect authentication — only which model the news pipeline asks for
    at fetch time. This keeps the model dropdown responsive without
    forcing the user to re-enter the API key each time.
    """
    data = payload.model_dump(exclude_unset=True)
    row = await upsert_settings(db, settings, current_user.id, payload=data)
    config = resolve_ai_config(settings, row)

    credentials_touched = (
        "news_ai_provider" in data or "api_key" in data or "news_ai_base_url" in data
    )
    if credentials_touched and config.provider != "none" and config.api_key is not None:
        result = await validate_credentials(config)
        if not result.ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.error or "credential validation failed",
            )

    return await get_settings_view(db, settings, current_user.id)


@router.post("/models", response_model=ProviderModelsRead)
async def list_provider_models(
    payload: ProviderModelsRequest,
    db: DbDep,
    current_user: UserDep,
    settings: SettingsDep,
) -> ProviderModelsRead:
    """List a provider's current models for the settings dropdown.

    A POST so a typed-but-unsaved ``api_key`` travels in the body, never
    in a URL or access log. Always returns a non-empty list; a failed
    live lookup comes back as ``error`` alongside the cached or built-in
    list rather than as an error status.
    """
    return await get_provider_models_view(
        db,
        settings,
        current_user.id,
        provider=payload.provider,
        unsaved_api_key=payload.api_key.strip() if payload.api_key else None,
        is_refresh=payload.is_refresh,
    )
