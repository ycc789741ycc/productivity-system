"""sprints, a ranked backlog and ChatGPT's sprint plan proposals

Revision ID: 0017_sprints_backlog
Revises: 0016_estimates_capacity
Create Date: 2026-11-22

Adds ``sprints`` (one Planned and one Active at most per user),
``sprint_plan_proposals`` (what ChatGPT suggests, applied only by the user),
``tickets.sprint_id`` (NULL = in the backlog), ``tickets.rank`` (backlog and
sprint order, backfilled by creation time) and
``user_settings.sprint_length_weeks`` (NULL = one week). Everything is
additive, so the previous release runs unchanged against this schema. The
downgrade drops it all, sprint history and proposals included (ADR 0008).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_sprints_backlog"
down_revision: str | None = "0016_estimates_capacity"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

SPRINT_STATUS = postgresql.ENUM("Planned", "Active", "Closed", name="sprint_status")
PROPOSAL_STATUS = postgresql.ENUM("Pending", "Applied", "Dismissed", name="sprint_proposal_status")


def upgrade() -> None:
    SPRINT_STATUS.create(op.get_bind())
    PROPOSAL_STATUS.create(op.get_bind())
    op.create_table(
        "sprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("goal", sa.String(200), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(name="sprint_status", create_type=False),
            nullable=False,
        ),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forecast_minutes", sa.Integer(), nullable=True),
        sa.Column("committed_minutes", sa.Integer(), nullable=True),
        sa.Column("done_minutes", sa.Integer(), nullable=True),
        sa.Column("capacity_adjustment_minutes", sa.Integer(), nullable=True),
        sa.Column("capacity_adjustment_note", sa.String(500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("owner_id", "number", name="uq_sprints_owner_number"),
        sa.CheckConstraint("end_at > start_at", name="ck_sprints_end_after_start"),
        sa.CheckConstraint(
            "capacity_adjustment_minutes BETWEEN -6000 AND 6000",
            name="ck_sprints_capacity_adjustment_minutes",
        ),
    )
    op.create_index(
        "uq_sprints_owner_planned",
        "sprints",
        ["owner_id"],
        unique=True,
        postgresql_where=sa.text("status = 'Planned'"),
    )
    op.create_index(
        "uq_sprints_owner_active",
        "sprints",
        ["owner_id"],
        unique=True,
        postgresql_where=sa.text("status = 'Active'"),
    )

    op.create_table(
        "sprint_plan_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sprint_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sprints.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(name="sprint_proposal_status", create_type=False),
            nullable=False,
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("capacity_adjustment_minutes", sa.Integer(), nullable=True),
        sa.Column("capacity_adjustment_note", sa.String(500), nullable=True),
        sa.Column("entries", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_sprint_plan_proposals_sprint_created",
        "sprint_plan_proposals",
        ["sprint_id", "created_at"],
    )

    op.add_column(
        "tickets",
        sa.Column(
            "sprint_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sprints.id", ondelete="SET NULL", name="fk_tickets_sprint_id"),
            nullable=True,
        ),
    )
    op.create_index("ix_tickets_sprint_id", "tickets", ["sprint_id"])
    op.add_column("tickets", sa.Column("rank", sa.Integer(), server_default="0", nullable=False))
    # Oldest first, per owner, so the backlog starts in creation order.
    op.execute(
        """
        UPDATE tickets AS t SET rank = ranked.position
        FROM (
            SELECT id, row_number() OVER (PARTITION BY owner_id ORDER BY created_at, id)
                AS position
            FROM tickets
        ) AS ranked
        WHERE t.id = ranked.id
        """
    )
    op.create_index("ix_tickets_owner_rank", "tickets", ["owner_id", "rank"])

    op.add_column(
        "user_settings", sa.Column("sprint_length_weeks", sa.SmallInteger(), nullable=True)
    )
    op.create_check_constraint(
        "ck_user_settings_sprint_length_weeks",
        "user_settings",
        "sprint_length_weeks BETWEEN 1 AND 4",
    )


def downgrade() -> None:
    op.drop_constraint("ck_user_settings_sprint_length_weeks", "user_settings", type_="check")
    op.drop_column("user_settings", "sprint_length_weeks")
    op.drop_index("ix_tickets_owner_rank", table_name="tickets")
    op.drop_column("tickets", "rank")
    op.drop_index("ix_tickets_sprint_id", table_name="tickets")
    op.drop_constraint("fk_tickets_sprint_id", "tickets", type_="foreignkey")
    op.drop_column("tickets", "sprint_id")
    op.drop_index("ix_sprint_plan_proposals_sprint_created", table_name="sprint_plan_proposals")
    op.drop_table("sprint_plan_proposals")
    op.drop_index("uq_sprints_owner_active", table_name="sprints")
    op.drop_index("uq_sprints_owner_planned", table_name="sprints")
    op.drop_table("sprints")
    PROPOSAL_STATUS.drop(op.get_bind())
    SPRINT_STATUS.drop(op.get_bind())
