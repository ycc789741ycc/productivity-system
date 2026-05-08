"""news subscriptions and posts

Revision ID: 0003_news
Revises: 0002_hierarchy_dates
Create Date: 2026-05-08

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_news"
down_revision: str | None = "0002_hierarchy_dates"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "news_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=False),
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
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.UniqueConstraint("owner_id", "source_url", name="uq_news_sub_owner_source"),
    )
    op.create_index(
        "ix_news_sub_owner_created",
        "news_subscriptions",
        ["owner_id", "created_at", "id"],
    )

    op.create_table(
        "news_posts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=True),
        sa.Column(
            "summary_bullets",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("subscription_id", "url", name="uq_news_post_sub_url"),
    )
    op.create_index(
        "ix_news_post_sub_fetched",
        "news_posts",
        ["subscription_id", "fetched_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_news_post_sub_fetched", table_name="news_posts")
    op.drop_table("news_posts")
    op.drop_index("ix_news_sub_owner_created", table_name="news_subscriptions")
    op.drop_table("news_subscriptions")
