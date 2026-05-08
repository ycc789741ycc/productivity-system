"""news: per-subscription top-K + cross-subscription digest

Revision ID: 0008_news_topk_digest
Revises: 0007_tickets_archived_at
Create Date: 2026-05-08

Three additions, all backwards-compatible:
  - ``news_subscriptions.max_articles`` — per-subscription cap on
    discovered articles (top-K most recent). Default 20 matches the
    previous global default in Settings.
  - ``user_settings.digest_prompt`` — user-editable system prompt for
    the cross-subscription digest. NULL = use the built-in default.
  - ``news_digests`` — one row per user holding the latest generated
    digest content + timestamp.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_news_topk_digest"
down_revision: str | None = "0007_tickets_archived_at"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "news_subscriptions",
        sa.Column(
            "max_articles",
            sa.Integer(),
            server_default="20",
            nullable=False,
        ),
    )
    op.add_column(
        "user_settings",
        sa.Column("digest_prompt", sa.Text(), nullable=True),
    )
    op.create_table(
        "news_digests",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("news_digests")
    op.drop_column("user_settings", "digest_prompt")
    op.drop_column("news_subscriptions", "max_articles")
