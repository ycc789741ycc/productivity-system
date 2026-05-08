"""ticket hierarchy + scheduled dates

Revision ID: 0002_hierarchy_dates
Revises: 0001_initial
Create Date: 2026-05-07

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_hierarchy_dates"
down_revision: str | None = "0001_initial"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    # parent_id is nullable: a ticket without a parent is a root. ON DELETE
    # SET NULL implements "promote children to root" when a parent is deleted.
    op.add_column(
        "tickets",
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_tickets_parent_id", "tickets", ["parent_id"])

    # Two-step add of start_at: nullable, backfill from created_at, then NOT
    # NULL — so existing rows preserve their actual start.
    op.add_column(
        "tickets",
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE tickets SET start_at = created_at WHERE start_at IS NULL")
    op.alter_column(
        "tickets",
        "start_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    op.add_column(
        "tickets",
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tickets", "due_at")
    op.drop_column("tickets", "start_at")
    op.drop_index("ix_tickets_parent_id", table_name="tickets")
    op.drop_column("tickets", "parent_id")
