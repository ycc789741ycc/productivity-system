"""user_settings: master enable/disable switch

Revision ID: 0005_user_settings_enabled
Revises: 0004_user_settings
Create Date: 2026-05-08

Adds the ``news_ai_enabled`` column. Existing rows backfill to TRUE so
nobody gets silently turned off by the upgrade. The column is NOT NULL
with a server default of TRUE so the next INSERT also defaults to "on".
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_user_settings_enabled"
down_revision: str | None = "0004_user_settings"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column(
            "news_ai_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("user_settings", "news_ai_enabled")
