import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth.models import Session
from productivity_system.config import Settings


def _now() -> datetime:
    return datetime.now(UTC)


async def create_session(db: AsyncSession, settings: Settings, user_id: uuid.UUID) -> Session:
    now = _now()
    session = Session(
        user_id=user_id,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.session_lifetime_days),
    )
    db.add(session)
    await db.flush()
    return session


async def get_active_session(db: AsyncSession, session_id: uuid.UUID) -> Session | None:
    stmt = select(Session).where(Session.id == session_id)
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None or session.expires_at <= _now():
        return None
    return session


async def touch_session(db: AsyncSession, settings: Settings, session: Session) -> None:
    now = _now()
    session.last_seen_at = now
    session.expires_at = now + timedelta(days=settings.session_lifetime_days)
    await db.flush()


async def revoke_session(db: AsyncSession, session: Session) -> None:
    await db.delete(session)
    await db.flush()
