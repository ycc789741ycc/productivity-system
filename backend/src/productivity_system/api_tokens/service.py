"""Persistence for personal API tokens.

Every query is scoped to the owner; the router turns a ``None`` into a 404 so
another user's token is indistinguishable from one that does not exist.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.api_tokens.models import ApiToken
from productivity_system.api_tokens.scopes import ApiTokenScope

# Not a secret: a fixed marker every token starts with, so a leaked one is
# recognisable (and greppable by secret scanners).
TOKEN_PREFIX = "pst_"  # noqa: S105
# Characters of the secret kept in clear for display: the marker plus six.
DISPLAY_PREFIX_LENGTH = len(TOKEN_PREFIX) + 6
# 32 random bytes: 256 bits, URL-safe base64 without padding.
TOKEN_RANDOM_BYTES = 32
MAX_TOKENS_PER_USER = 20


class TokenLimitReachedError(Exception):
    """The owner already holds ``MAX_TOKENS_PER_USER`` tokens."""


@dataclass(frozen=True)
class CreatedApiToken:
    row: ApiToken
    secret: str


def get_token_hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


async def create_api_token(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    name: str,
    scopes: list[ApiTokenScope],
) -> CreatedApiToken:
    count_stmt = select(func.count()).select_from(ApiToken).where(ApiToken.user_id == user_id)
    if int((await db.execute(count_stmt)).scalar_one()) >= MAX_TOKENS_PER_USER:
        raise TokenLimitReachedError(
            f"You already have {MAX_TOKENS_PER_USER} tokens. Revoke one to create another."
        )

    secret = TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_RANDOM_BYTES)
    row = ApiToken(
        user_id=user_id,
        name=name,
        token_prefix=secret[:DISPLAY_PREFIX_LENGTH],
        token_hash=get_token_hash(secret),
        scopes=[scope.value for scope in scopes],
    )
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return CreatedApiToken(row=row, secret=secret)


async def get_api_tokens(db: AsyncSession, user_id: uuid.UUID) -> list[ApiToken]:
    stmt = (
        select(ApiToken)
        .where(ApiToken.user_id == user_id)
        .order_by(ApiToken.created_at.desc(), ApiToken.id.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_api_token(
    db: AsyncSession, user_id: uuid.UUID, token_id: uuid.UUID
) -> ApiToken | None:
    stmt = select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_api_token_by_secret(db: AsyncSession, secret: str) -> ApiToken | None:
    if not secret.startswith(TOKEN_PREFIX):
        return None
    stmt = select(ApiToken).where(ApiToken.token_hash == get_token_hash(secret))
    return (await db.execute(stmt)).scalar_one_or_none()


async def update_api_token_last_used(db: AsyncSession, token: ApiToken) -> None:
    token.last_used_at = datetime.now(UTC)
    await db.flush()


async def delete_api_token(db: AsyncSession, token: ApiToken) -> None:
    """Revoke: the row goes, so the secret stops authenticating at once."""
    await db.delete(token)
    await db.flush()
