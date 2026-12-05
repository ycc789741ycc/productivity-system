"""Reading materials and the tickets and skills that link them (ADR 0012).

A material belongs to one owner. It links to any number of their tickets
and learning skills; deleting either side removes only the link.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base


class MaterialOrigin(enum.StrEnum):
    """Who wrote a material or made a link: decided by the server from how the
    request authenticated, never sent by the client."""

    CHATGPT = "ChatGPT"
    OWNER = "Owner"


def _origin_enum() -> SAEnum:
    return SAEnum(
        MaterialOrigin,
        name="material_origin",
        values_callable=lambda enum_: [member.value for member in enum_],
    )


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # Markdown source (ADR 0011). Optional: a material may be links only.
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # [{"url": "https://…", "title": "…" | null}], in the order given.
    sources: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    origin: Mapped[MaterialOrigin] = mapped_column(_origin_enum(), nullable=False)
    # What it was created for, if anything: deleting that ticket or goal deletes
    # the material too, unless it is used elsewhere by then (then it is kept and
    # this is cleared by the FK).
    created_for_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True
    )
    created_for_goal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_goals.id", ondelete="SET NULL"), nullable=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the body last changed; read_at before it means "updated since read".
    body_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Set by edits only: marking a material read doesn't move it in the library.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        # The library lists newest-updated first, per owner.
        Index("ix_materials_owner_updated", "owner_id", "updated_at"),
        Index("ix_materials_tags", "tags", postgresql_using="gin"),
        Index("ix_materials_created_for_ticket", "created_for_ticket_id"),
        Index("ix_materials_created_for_goal", "created_for_goal_id"),
        CheckConstraint("length(btrim(title)) > 0", name="ck_materials_title_not_blank"),
    )


class TicketMaterial(Base):
    __tablename__ = "ticket_materials"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True
    )
    linked_by: Mapped[MaterialOrigin] = mapped_column(_origin_enum(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # The primary key serves "materials of a ticket"; this serves the reverse.
    __table_args__ = (Index("ix_ticket_materials_material", "material_id"),)


class SkillMaterial(Base):
    __tablename__ = "skill_materials"

    learning_skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_skills.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True
    )
    # Reading order within the skill; a question cites a material by it.
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (Index("ix_skill_materials_material", "material_id"),)
