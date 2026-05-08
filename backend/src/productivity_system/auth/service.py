from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.auth.models import User
from productivity_system.auth.password import (
    fake_verify,
    hash_password,
    verify_password,
)
from productivity_system.config import Settings


class UsernameTakenError(Exception):
    """Raised when a registration request collides with an existing username."""

    def __init__(self, username: str) -> None:
        super().__init__(f"username {username!r} is already taken")
        self.username = username


async def authenticate(db: AsyncSession, username: str, password: str) -> User | None:
    stmt = select(User).where(User.username == username)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        fake_verify(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


async def bootstrap_admin(db: AsyncSession, settings: Settings) -> None:
    """Idempotent: ensure the configured admin user exists and matches the env password."""
    stmt = select(User).where(User.username == settings.admin_username)
    user = (await db.execute(stmt)).scalar_one_or_none()

    desired = settings.admin_password.get_secret_value()

    if user is None:
        db.add(
            User(
                username=settings.admin_username,
                password_hash=hash_password(desired),
            )
        )
        await db.commit()
        return

    if not verify_password(desired, user.password_hash):
        user.password_hash = hash_password(desired)
        await db.commit()


async def register_user(db: AsyncSession, username: str, password: str) -> User:
    """Insert a new user; raises UsernameTakenError on unique-constraint violation."""
    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise UsernameTakenError(username) from exc
    return user
