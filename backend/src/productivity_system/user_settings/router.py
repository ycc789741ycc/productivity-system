from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth import get_current_user
from productivity_system.auth.models import User
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session
from productivity_system.news.summarizer.validate import validate_credentials
from productivity_system.user_settings.schemas import UserSettingsRead, UserSettingsUpdate
from productivity_system.user_settings.service import (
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
    against the provider's API, and only commit if it works.

    Validation order:
      1. Apply payload to the in-memory settings row (still inside the
         request transaction — nothing has been committed yet).
      2. Resolve the prospective ``ResolvedAIConfig`` from env + new row.
      3. If the effective provider is not ``"none"`` and a key is in
         place, hit the provider's models endpoint with that key.
      4. On failure: raise HTTPException → ``get_session`` rolls back.
      5. On success: return the updated view; ``get_session`` commits.
    """
    data = payload.model_dump(exclude_unset=True)
    row = await upsert_settings(db, settings, current_user.id, payload=data)
    config = resolve_ai_config(settings, row)

    # Only validate when summarization is on and a key is available. A
    # provider with no key resolves to NullSummarizer at fetch time —
    # there is nothing to authenticate against.
    if config.provider != "none" and config.api_key is not None:
        result = await validate_credentials(config)
        if not result.ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.error or "credential validation failed",
            )

    return await get_settings_view(db, settings, current_user.id)
