from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from productivity_system.api_tokens.scopes import ApiTokenScope


class ApiTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    scopes: list[ApiTokenScope] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Name must not be blank")
        return stripped

    @field_validator("scopes")
    @classmethod
    def _dedupe_scopes(cls, v: list[ApiTokenScope]) -> list[ApiTokenScope]:
        return list(dict.fromkeys(v))


class ApiTokenRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    token_prefix: str
    scopes: list[ApiTokenScope]
    created_at: datetime
    last_used_at: datetime | None


class ApiTokenCreated(ApiTokenRead):
    # The secret, returned once at creation and never again.
    token: str


class ApiTokenListResponse(BaseModel):
    items: list[ApiTokenRead]
