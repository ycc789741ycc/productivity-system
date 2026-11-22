from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base


class UserSettings(Base):
    """Per-user overrides for AI provider and credentials.

    One row per user (``user_id`` is both PK and FK). All fields are
    nullable: a NULL ``news_ai_provider`` means "use the env-var
    default"; explicit ``"none"`` means "disable AI for this
    user even if the env says otherwise". A single ``api_key_encrypted``
    column carries the credential for whichever provider is currently
    selected — switching providers replaces the key. See
    ``user_settings.crypto`` for the symmetric encryption scheme.
    """

    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Master switch for the AI feature. False turns AI off
    # regardless of provider/key, while preserving the configuration so
    # re-enabling does not lose state. Defaults to True so a user with no
    # row yet still inherits whatever the env defaults dictate.
    news_ai_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    news_ai_provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Optional model override scoped to the chosen provider. NULL means
    # "use the provider's default" (see ai.models).
    news_ai_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Endpoint for the "vllm" provider — a self-hosted, OpenAI-compatible
    # server has no fixed hostname the way Claude/OpenAI do, so it must be
    # supplied per user. Unused (and ignored) for every other provider.
    news_ai_base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    api_key_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    # Estimated hours the user expects to finish in a normal week. NULL =
    # not set; the progress page then shows no load or capacity figures.
    weekly_capacity_hours: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # Length of each new sprint in weeks. NULL = the default, one week.
    sprint_length_weeks: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "weekly_capacity_hours BETWEEN 1 AND 168",
            name="ck_user_settings_weekly_capacity_hours",
        ),
        CheckConstraint(
            "sprint_length_weeks BETWEEN 1 AND 4",
            name="ck_user_settings_sprint_length_weeks",
        ),
    )
