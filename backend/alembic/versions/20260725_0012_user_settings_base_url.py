"""user_settings: per-user vLLM base URL

Revision ID: 0012_user_settings_base_url
Revises: 0011_flashcard_tags_and_reviews
Create Date: 2026-07-25

Adds the ``news_ai_base_url`` column, used by the "vllm" provider to
point at a self-hosted, OpenAI-compatible server. NULL for every other
provider.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_user_settings_base_url"
down_revision: str | None = "0011_flashcard_tags_and_reviews"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column("news_ai_base_url", sa.String(512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_settings", "news_ai_base_url")
