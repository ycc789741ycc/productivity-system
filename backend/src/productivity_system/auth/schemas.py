import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr


# Stricter than LoginRequest: rejects whitespace and reserved characters that
# would surprise the user in URLs, logs, or shell sessions, while still
# allowing email-style usernames (the leading-local part). Existing accounts
# created via env-var bootstrap are unaffected — this only constrains new
# self-service registrations.
USERNAME_PATTERN = r"^[a-zA-Z0-9_.@-]+$"


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64, pattern=USERNAME_PATTERN)
    password: SecretStr = Field(min_length=8, max_length=200)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    created_at: datetime


class SessionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


class CurrentSessionResponse(BaseModel):
    session: SessionView
    user: UserPublic
