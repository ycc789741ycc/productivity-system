"""flashcards: add tags array and review-history table

Revision ID: 0011_flashcard_tags_and_reviews
Revises: 0010_flashcards
Create Date: 2026-05-31

Adds:
- ``tags TEXT[]`` column to ``flashcards`` (GIN-indexed for containment queries)
- ``flashcard_reviews`` table recording every individual review event so the
  stats dashboard can aggregate outcomes by tag over arbitrary time windows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_flashcard_tags_and_reviews"
down_revision: str | None = "0010_flashcards"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "flashcards",
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_flashcards_tags",
        "flashcards",
        ["tags"],
        postgresql_using="gin",
    )

    op.create_table(
        "flashcard_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "flashcard_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("flashcards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("outcome", sa.String(10), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('got_it', 'forgot')",
            name="ck_flashcard_reviews_outcome",
        ),
    )
    op.create_index(
        "ix_flashcard_reviews_owner_day",
        "flashcard_reviews",
        ["owner_id", "reviewed_at"],
    )
    op.create_index(
        "ix_flashcard_reviews_flashcard",
        "flashcard_reviews",
        ["flashcard_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_flashcard_reviews_flashcard", table_name="flashcard_reviews")
    op.drop_index("ix_flashcard_reviews_owner_day", table_name="flashcard_reviews")
    op.drop_table("flashcard_reviews")
    op.drop_index("ix_flashcards_tags", table_name="flashcards")
    op.drop_column("flashcards", "tags")
