"""knowledge: reading materials linked to tickets and learning skills

Revision ID: 0020_knowledge_materials
Revises: 0019_ticket_comments
Create Date: 2026-12-05

Adds ``materials`` (a Markdown body, source URLs, tags and read state per
owner), ``ticket_materials`` and ``skill_materials`` (links that cascade with
either side), and a nullable ``citation`` on ``skill_questions`` and
``skill_answers``: the section of a material a test question draws on,
snapshotted when the test is written (ADR 0012).

New tables and nullable columns only, so the previous release runs
unchanged against this schema. Indexes:

- ``ix_materials_owner_updated``: the library lists an owner's materials,
  most recently updated first.
- ``ix_materials_tags`` (GIN): filtering the library by tag.
- ``ix_ticket_materials_material`` / ``ix_skill_materials_material``: a
  material's page lists the tickets and skills linking it.

The downgrade drops every material, link and citation.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020_knowledge_materials"
down_revision: str | None = "0019_ticket_comments"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ORIGIN = postgresql.ENUM("ChatGPT", "Owner", name="material_origin", create_type=False)


def upgrade() -> None:
    ORIGIN.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "materials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column(
            "sources", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "tags", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("origin", ORIGIN, nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "body_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("length(btrim(title)) > 0", name="ck_materials_title_not_blank"),
    )
    op.create_index("ix_materials_owner_updated", "materials", ["owner_id", "updated_at"])
    op.create_index("ix_materials_tags", "materials", ["tags"], postgresql_using="gin")

    op.create_table(
        "ticket_materials",
        sa.Column(
            "ticket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "material_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("materials.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("linked_by", ORIGIN, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_ticket_materials_material", "ticket_materials", ["material_id"])

    op.create_table(
        "skill_materials",
        sa.Column(
            "learning_skill_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("learning_skills.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "material_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("materials.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index("ix_skill_materials_material", "skill_materials", ["material_id"])

    op.add_column("skill_questions", sa.Column("citation", postgresql.JSONB(), nullable=True))
    op.add_column("skill_answers", sa.Column("citation", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("skill_answers", "citation")
    op.drop_column("skill_questions", "citation")
    op.drop_index("ix_skill_materials_material", table_name="skill_materials")
    op.drop_table("skill_materials")
    op.drop_index("ix_ticket_materials_material", table_name="ticket_materials")
    op.drop_table("ticket_materials")
    op.drop_index("ix_materials_tags", table_name="materials")
    op.drop_index("ix_materials_owner_updated", table_name="materials")
    op.drop_table("materials")
    ORIGIN.drop(op.get_bind(), checkfirst=True)
