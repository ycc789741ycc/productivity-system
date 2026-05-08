from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth.schemas import (
    CurrentSessionResponse,
    RegisterRequest,
    SessionView,
    UserPublic,
)
from productivity_system.auth.service import UsernameTakenError, register_user
from productivity_system.auth.sessions import create_session
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session

router = APIRouter(prefix="/users", tags=["users"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _set_session_cookie(response: Response, settings: Settings, session_id: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_id,
        max_age=settings.session_lifetime_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: DbDep,
    response: Response,
    settings: SettingsDep,
) -> CurrentSessionResponse:
    """Open registration: create a new account and start a session for it."""
    try:
        user = await register_user(db, payload.username, payload.password.get_secret_value())
    except UsernameTakenError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken",
        ) from exc

    session = await create_session(db, settings, user.id)
    _set_session_cookie(response, settings, str(session.id))

    return CurrentSessionResponse(
        session=SessionView.model_validate(session),
        user=UserPublic.model_validate(user),
    )


__all__ = ["router"]
