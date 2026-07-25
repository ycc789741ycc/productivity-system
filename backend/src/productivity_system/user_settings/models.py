from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, LargeBinary, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base


class UserSettings(Base):
    """Per-user overrides for AI provider and credentials.

    One row per user (``user_id`` is both PK and FK). All fields are
    nullable: a NULL ``news_ai_provider`` means "use the env-var
    default"; explicit ``"none"`` means "disable summarization for this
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
    # Master switch for the AI feature. False forces NullSummarizer
    # regardless of provider/key, while preserving the configuration so
    # re-enabling does not lose state. Defaults to True so a user with no
    # row yet still inherits whatever the env defaults dictate.
    news_ai_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    news_ai_provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # Optional model override scoped to the chosen provider. NULL means
    # "use the provider's default" (see news.summarizer.models).
    news_ai_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Endpoint for the "vllm" provider — a self-hosted, OpenAI-compatible
    # server has no fixed hostname the way Claude/OpenAI do, so it must be
    # supplied per user. Unused (and ignored) for every other provider.
    news_ai_base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    api_key_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    # Override for the cross-subscription digest's system prompt. NULL
    # means "use the built-in default" (see news.digest.DEFAULT_PROMPT).
    digest_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ModelCatalogCache(Base):
    """Cached snapshot of a provider's model list, scoped per user.

    Live fetched with the user's own API key — different users on the
    same provider may legitimately see different lists (org-scoped
    models, beta access). The row is upserted on demand when the user
    opens the settings page and the existing entry is missing or older
    than the TTL; there is no background scheduler.
    """

    __tablename__ = "model_catalog_cache"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # ``"claude"`` or ``"openai"``. ``"none"`` is never cached.
    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    # Ordered list of model IDs as fetched. JSONB so future entries can
    # carry display names without a schema change.
    model_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
