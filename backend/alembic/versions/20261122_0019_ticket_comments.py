"""ticket comments: free-form notes the owner leaves on a ticket

Revision ID: 0019_ticket_comments
Revises: 0018_learning_maps
Create Date: 2026-11-22

Adds ``ticket_comments``. Rows cascade with their ticket and their owner.
A new table only, so the previous release runs unchanged against this
schema. The downgrade drops the table and every comment with it (ADR 0010).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019_ticket_comments"
down_revision: str | None = "0018_learning_maps"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ticket_comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(btrim(body)) > 0", name="ck_ticket_comments_body_not_blank"),
    )
    op.create_index(
        "ix_ticket_comments_ticket_created", "ticket_comments", ["ticket_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_ticket_comments_ticket_created", table_name="ticket_comments")
    op.drop_table("ticket_comments")
