"""user_settings: per-user provider model-catalog cache

Revision ID: 0009_model_catalog_cache
Revises: 0008_news_topk_digest
Create Date: 2026-05-08

Adds ``model_catalog_cache`` — one row per (user, provider) holding the
list of model IDs fetched live from that provider's ``/models`` endpoint
with the user's own API key. Refreshed on demand when stale (>24h);
falls back to the hardcoded registry on fetch failure.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_model_catalog_cache"
down_revision: str | None = "0008_news_topk_digest"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_catalog_cache",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("provider", sa.String(16), primary_key=True),
        sa.Column("model_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("model_catalog_cache")
