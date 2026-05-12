"""flashcards: spaced-repetition card table

Revision ID: 0010_flashcards
Revises: 0009_model_catalog_cache
Create Date: 2026-05-11

Adds the ``flashcards`` table for the spaced-repetition card system.
Each card carries its own ``max_iterations`` cap — the number of
successful reviews that retire it — set at creation time.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_flashcards"
down_revision: str | None = "0009_model_catalog_cache"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "flashcards",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("front", sa.String(500), nullable=False),
        sa.Column("back", sa.Text(), nullable=False),
        sa.Column("iteration", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_iterations", sa.Integer(), nullable=False),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "max_iterations >= 1 AND max_iterations <= 100",
            name="ck_flashcards_max_iter_range",
        ),
        sa.CheckConstraint("iteration >= 0", name="ck_flashcards_iteration_nonneg"),
    )
    op.create_index(
        "ix_flashcards_owner_created",
        "flashcards",
        ["owner_id", "created_at", "id"],
    )
    op.create_index(
        "ix_flashcards_owner_due",
        "flashcards",
        ["owner_id", "next_review_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_flashcards_owner_due", table_name="flashcards")
    op.drop_index("ix_flashcards_owner_created", table_name="flashcards")
    op.drop_table("flashcards")
