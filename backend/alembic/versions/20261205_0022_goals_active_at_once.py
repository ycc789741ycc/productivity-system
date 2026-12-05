"""learning: ChatGPT's maps are Active at once

Revision ID: 0022_goals_active_at_once
Revises: 0021_material_created_for
Create Date: 2026-12-05

Learning maps no longer wait as Drafts for the user to accept (ADR 0013), and
the accept route is gone, so every Draft goal becomes Active now, accepted
at the moment of the migration. The ``Draft`` value stays in the
``learning_goal_status`` enum: Postgres can't drop an enum value in place, and
nothing writes it any more.

The downgrade changes nothing: which goals were Drafts isn't kept.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_goals_active_at_once"
down_revision: str | None = "0021_material_created_for"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE learning_goals SET status = 'Active', accepted_at = coalesce(accepted_at, now()) "
        "WHERE status = 'Draft'"
    )


def downgrade() -> None:
    pass
