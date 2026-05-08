from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth.dependencies import get_current_session_and_user
from productivity_system.auth.models import Session, User
from productivity_system.auth.schemas import (
    CurrentSessionResponse,
    LoginRequest,
    SessionView,
    UserPublic,
)
from productivity_system.auth.service import authenticate
from productivity_system.auth.sessions import (
    create_session,
    revoke_session,
)
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session

router = APIRouter(prefix="/sessions", tags=["sessions"])

DbDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
CurrentDep = Annotated[tuple[Session, User], Depends(get_current_session_and_user)]


def _set_session_cookie(response: Response, settings: Settings, session: Session) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=str(session.id),
        max_age=settings.session_lifetime_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def login(
    payload: LoginRequest,
    db: DbDep,
    response: Response,
    settings: SettingsDep,
) -> CurrentSessionResponse:
    user = await authenticate(db, payload.username, payload.password.get_secret_value())
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    session = await create_session(db, settings, user.id)

    _set_session_cookie(response, settings, session)

    return CurrentSessionResponse(
        session=SessionView.model_validate(session),
        user=UserPublic.model_validate(user),
    )


@router.get("/current")
async def current_session(current: CurrentDep) -> CurrentSessionResponse:
    session, user = current
    return CurrentSessionResponse(
        session=SessionView.model_validate(session),
        user=UserPublic.model_validate(user),
    )


@router.delete("/current", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    db: DbDep,
    response: Response,
    settings: SettingsDep,
    current: CurrentDep,
) -> Response:
    session, _ = current
    await revoke_session(db, session)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router"]
