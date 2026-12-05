"""knowledge: what a material was created for

Revision ID: 0021_material_created_for
Revises: 0020_knowledge_materials
Create Date: 2026-12-05

Adds ``materials.created_for_ticket_id`` and ``materials.created_for_goal_id``:
the ticket a material was saved for, or the learning goal whose map wrote it.
Deleting that ticket or goal deletes the material unless something else uses
it; the FKs are ``SET NULL`` so a material kept that way just loses the
pointer (ADR 0012). Existing materials get neither, so nothing already saved
is deleted by this change.

Nullable columns only, so the previous release runs unchanged. Each column is
indexed: deleting a ticket or goal looks up the materials created for it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021_material_created_for"
down_revision: str | None = "0020_knowledge_materials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "materials",
        sa.Column(
            "created_for_ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "materials",
        sa.Column(
            "created_for_goal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("learning_goals.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_materials_created_for_ticket", "materials", ["created_for_ticket_id"])
    op.create_index("ix_materials_created_for_goal", "materials", ["created_for_goal_id"])


def downgrade() -> None:
    op.drop_index("ix_materials_created_for_goal", table_name="materials")
    op.drop_index("ix_materials_created_for_ticket", table_name="materials")
    op.drop_column("materials", "created_for_goal_id")
    op.drop_column("materials", "created_for_ticket_id")
