"""Authentication for the few routes that accept a personal API token.

``require_scope(scope)`` builds a dependency that accepts either:

- ``Authorization: Bearer <token>`` naming a token that holds ``scope``, or
- the session cookie, exactly as ``get_current_user`` does (a signed-in
  browser has every scope).

A bearer header wins over a cookie when both are sent. Status codes:

- 401: no credentials, an unknown or revoked token, or a malformed header.
- 403: a valid token that lacks the scope. Saying so is safe: the caller
  already proved it holds a token of this user's.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens.scopes import ApiTokenScope
from productivity_system.api_tokens.service import (
    get_api_token_by_secret,
    update_api_token_last_used,
)
from productivity_system.auth import resolve_session
from productivity_system.auth.models import User
from productivity_system.config import Settings, get_settings
from productivity_system.db import get_session

DbDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_BEARER = "bearer"


def _invalid_token() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or revoked API token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def parse_bearer_token(header: str) -> str | None:
    """The token from an ``Authorization`` value, or None if it is not Bearer."""
    scheme, _, credentials = header.partition(" ")
    if scheme.lower() != _BEARER:
        return None
    credentials = credentials.strip()
    return credentials or None


def require_scope(scope: ApiTokenScope) -> Callable[..., Awaitable[User]]:
    async def dependency(request: Request, db: DbDep, settings: SettingsDep) -> User:
        header = request.headers.get("authorization")
        if header is None:
            _session, user = await resolve_session(request, db, settings)
            return user

        secret = parse_bearer_token(header)
        if secret is None:
            raise _invalid_token()
        token = await get_api_token_by_secret(db, secret)
        if token is None:
            raise _invalid_token()
        owner = await db.get(User, token.user_id)
        if owner is None:
            raise _invalid_token()
        if scope.value not in token.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This API token lacks the {scope.value} scope",
            )
        await update_api_token_last_used(db, token)
        return owner

    return dependency


def require_token_scope(scope: ApiTokenScope) -> Callable[..., Awaitable[User]]:
    """Like ``require_scope``, but a session cookie is not enough: the caller
    must send a token holding ``scope``. For acts that record who did them,
    such as ChatGPT scoring an answer (ADR 0009)."""
    accept = require_scope(scope)

    async def dependency(request: Request, db: DbDep, settings: SettingsDep) -> User:
        if request.headers.get("authorization") is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Only an API token with the {scope.value} scope can do this",
            )
        return await accept(request, db, settings)

    return dependency
