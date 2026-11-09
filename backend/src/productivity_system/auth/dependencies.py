import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth.models import Session, User
from productivity_system.auth.sessions import get_active_session, touch_session
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session

DbDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _parse_session_id(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Cookie"},
    )


async def resolve_session(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> tuple[Session, User]:
    """Authenticate the request by its session cookie, and extend the session.

    Cookie only, on purpose: every route that depends on it rejects an API
    token. A route that should accept a token opts in through
    ``api_tokens.require_scope``.
    """
    session_id = _parse_session_id(request.cookies.get(settings.session_cookie_name))
    if session_id is None:
        raise _unauthorized()

    session = await get_active_session(db, session_id)
    if session is None:
        raise _unauthorized()

    user = await db.get(User, session.user_id)
    if user is None:
        raise _unauthorized()

    await touch_session(db, settings, session)

    return session, user


async def get_current_session(
    pair: Annotated[tuple[Session, User], Depends(resolve_session)],
) -> Session:
    return pair[0]


async def get_current_user(
    pair: Annotated[tuple[Session, User], Depends(resolve_session)],
) -> User:
    return pair[1]


async def get_current_session_and_user(
    pair: Annotated[tuple[Session, User], Depends(resolve_session)],
) -> tuple[Session, User]:
    return pair
