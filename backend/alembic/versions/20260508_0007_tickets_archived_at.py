"""tickets: manual archive timestamp

Revision ID: 0007_tickets_archived_at
Revises: 0006_user_settings_model
Create Date: 2026-05-08

Adds the ``archived_at`` column. NULL means not manually archived.
The existing auto-archive predicate (Done + 7 days) is preserved at
query time and now ORs with this column to determine what shows up in
the Archive view.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_tickets_archived_at"
down_revision: str | None = "0006_user_settings_model"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tickets", "archived_at")
