"""drop the news module's tables and the digest prompt

Revision ID: 0014_drop_news
Revises: 0013_api_tokens_imports
Create Date: 2026-11-21

The news module (subscriptions, posts, the cross-subscription digest) is
removed. This drops ``news_posts``, ``news_subscriptions``, ``news_digests``
and ``user_settings.digest_prompt``, so their data is gone for good.

Destructive: the release before this one reads these tables. That's fine
because ``roll-out`` stops the old app before ``start-app`` migrates, and it
refuses a rollback past this migration (fix forward instead). The downgrade,
for ``make rollback``, recreates the schema as 0003 and 0008 left it, with
every table empty: the data does not come back.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_drop_news"
down_revision: str | None = "0013_api_tokens_imports"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("news_digests")
    op.drop_index("ix_news_post_sub_fetched", table_name="news_posts")
    op.drop_table("news_posts")
    op.drop_index("ix_news_sub_owner_created", table_name="news_subscriptions")
    op.drop_table("news_subscriptions")
    op.drop_column("user_settings", "digest_prompt")


def downgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column("digest_prompt", sa.Text(), nullable=True),
    )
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
        sa.Column("max_articles", sa.Integer(), server_default="20", nullable=False),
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
