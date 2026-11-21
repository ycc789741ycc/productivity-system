"""time estimates on tickets and a weekly capacity per user

Revision ID: 0016_estimates_capacity
Revises: 0015_ticket_events
Create Date: 2026-11-21

Adds ``tickets.estimate_minutes`` (nullable; one of six fixed sizes from
half an hour to two days) and ``user_settings.weekly_capacity_hours``
(nullable; 1-168). Both are additive and nullable, so the previous release
runs unchanged against this schema. The downgrade drops both columns and
the estimates and capacity with them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_estimates_capacity"
down_revision: str | None = "0015_ticket_events"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("estimate_minutes", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        "ck_tickets_estimate_minutes",
        "tickets",
        "estimate_minutes IN (30, 60, 120, 240, 480, 960)",
    )
    op.add_column(
        "user_settings", sa.Column("weekly_capacity_hours", sa.SmallInteger(), nullable=True)
    )
    op.create_check_constraint(
        "ck_user_settings_weekly_capacity_hours",
        "user_settings",
        "weekly_capacity_hours BETWEEN 1 AND 168",
    )


def downgrade() -> None:
    op.drop_constraint("ck_user_settings_weekly_capacity_hours", "user_settings", type_="check")
    op.drop_column("user_settings", "weekly_capacity_hours")
    op.drop_constraint("ck_tickets_estimate_minutes", "tickets", type_="check")
    op.drop_column("tickets", "estimate_minutes")
