"""user_settings: per-user model selection

Revision ID: 0006_user_settings_model
Revises: 0005_user_settings_enabled
Create Date: 2026-05-08

Adds the ``news_ai_model`` column. NULL means "use the provider's
default" — letting users opt in to a specific model only when they
care about something other than the default.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_user_settings_model"
down_revision: str | None = "0005_user_settings_enabled"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column("news_ai_model", sa.String(64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_settings", "news_ai_model")
