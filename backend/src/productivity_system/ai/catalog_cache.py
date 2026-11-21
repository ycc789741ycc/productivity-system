"""The ``model_catalog_cache`` table that ``catalog`` reads and writes."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base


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
