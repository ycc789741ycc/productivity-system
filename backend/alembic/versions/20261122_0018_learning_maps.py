"""learning goals, skill maps, skill tests and attempts

Revision ID: 0018_learning_maps
Revises: 0017_sprints_backlog
Create Date: 2026-11-22

Adds ``learning_goals`` (Draft until the user accepts the map ChatGPT
planned), ``learning_skills`` with ``learning_skill_prerequisites``,
``skill_questions`` (each skill's current test), ``skill_attempts`` and
``skill_answers`` (each answer keeps a copy of its question, so a new test
never rewrites old attempts). Everything is new tables, so the previous
release runs unchanged against this schema. The downgrade drops them all,
attempt history included (ADR 0009).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_learning_maps"
down_revision: str | None = "0017_sprints_backlog"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

GOAL_STATUS = postgresql.ENUM("Draft", "Active", name="learning_goal_status")
QUESTION_KIND = postgresql.ENUM("Choice", "Open", name="skill_question_kind")
ATTEMPT_STATUS = postgresql.ENUM(
    "Awaiting evaluation", "Passed", "Failed", name="skill_attempt_status"
)
GRADER = postgresql.ENUM("Self", "ChatGPT", name="skill_grader")


def _uuid_pk() -> sa.Column[object]:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)


def _fk(name: str, target: str, *, is_primary: bool = False) -> sa.Column[object]:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey(target, ondelete="CASCADE"),
        primary_key=is_primary,
        nullable=False,
    )


def _enum_col(name: str, type_name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, postgresql.ENUM(name=type_name, create_type=False), nullable=nullable)


def _now_col(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in (GOAL_STATUS, QUESTION_KIND, ATTEMPT_STATUS, GRADER):
        enum_type.create(bind)

    op.create_table(
        "learning_goals",
        _uuid_pk(),
        _fk("owner_id", "users.id"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _enum_col("status", "learning_goal_status"),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        _now_col("created_at"),
        _now_col("updated_at"),
    )
    op.create_index("ix_learning_goals_owner_created", "learning_goals", ["owner_id", "created_at"])

    op.create_table(
        "learning_skills",
        _uuid_pk(),
        _fk("learning_goal_id", "learning_goals.id"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_learning_skills_goal_position", "learning_skills", ["learning_goal_id", "position"]
    )

    op.create_table(
        "learning_skill_prerequisites",
        _fk("learning_skill_id", "learning_skills.id", is_primary=True),
        _fk("prerequisite_learning_skill_id", "learning_skills.id", is_primary=True),
        sa.CheckConstraint(
            "learning_skill_id <> prerequisite_learning_skill_id",
            name="ck_learning_skill_prerequisites_not_self",
        ),
    )

    op.create_table(
        "skill_questions",
        _uuid_pk(),
        _fk("learning_skill_id", "learning_skills.id"),
        sa.Column("position", sa.Integer(), nullable=False),
        _enum_col("kind", "skill_question_kind"),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=True),
        sa.Column("correct_option_index", sa.Integer(), nullable=True),
        sa.Column("rubric", postgresql.JSONB(), nullable=True),
    )
    op.create_index(
        "ix_skill_questions_skill_position", "skill_questions", ["learning_skill_id", "position"]
    )

    op.create_table(
        "skill_attempts",
        _uuid_pk(),
        _fk("owner_id", "users.id"),
        _fk("learning_skill_id", "learning_skills.id"),
        _enum_col("status", "skill_attempt_status"),
        _enum_col("grader", "skill_grader"),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("max_points", sa.Integer(), nullable=False),
        _now_col("created_at"),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("points BETWEEN 0 AND max_points", name="ck_skill_attempts_points"),
    )
    op.create_index(
        "ix_skill_attempts_skill_created", "skill_attempts", ["learning_skill_id", "created_at"]
    )

    op.create_table(
        "skill_answers",
        _uuid_pk(),
        _fk("skill_attempt_id", "skill_attempts.id"),
        sa.Column("position", sa.Integer(), nullable=False),
        _enum_col("kind", "skill_question_kind"),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=True),
        sa.Column("correct_option_index", sa.Integer(), nullable=True),
        sa.Column("rubric", postgresql.JSONB(), nullable=True),
        sa.Column("chosen_option_index", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("rubric_ticks", postgresql.JSONB(), nullable=True),
        _enum_col("evaluated_by", "skill_grader", nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("chatgpt_ticks", postgresql.JSONB(), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("override_reason", sa.String(1000), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_skill_answers_attempt_position", "skill_answers", ["skill_attempt_id", "position"]
    )


def downgrade() -> None:
    op.drop_index("ix_skill_answers_attempt_position", table_name="skill_answers")
    op.drop_table("skill_answers")
    op.drop_index("ix_skill_attempts_skill_created", table_name="skill_attempts")
    op.drop_table("skill_attempts")
    op.drop_index("ix_skill_questions_skill_position", table_name="skill_questions")
    op.drop_table("skill_questions")
    op.drop_table("learning_skill_prerequisites")
    op.drop_index("ix_learning_skills_goal_position", table_name="learning_skills")
    op.drop_table("learning_skills")
    op.drop_index("ix_learning_goals_owner_created", table_name="learning_goals")
    op.drop_table("learning_goals")
    bind = op.get_bind()
    for enum_type in (GRADER, ATTEMPT_STATUS, QUESTION_KIND, GOAL_STATUS):
        enum_type.drop(bind)
