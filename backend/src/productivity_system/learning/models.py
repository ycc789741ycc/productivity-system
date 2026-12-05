"""Learning goals, their skill maps, skill tests and test attempts (ADR 0009).

An attempt copies each question into its answers (prompt, options, correct
option, rubric), so replacing a skill's questions for a retake never
rewrites the history of earlier attempts.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from productivity_system.db import Base
from productivity_system.learning.scoring import AttemptStatus


class GoalStatus(enum.StrEnum):
    # No longer written: ChatGPT's maps are Active at once (ADR 0013), and
    # migration 0022 made every Draft Active. Kept because the database enum
    # still has the value.
    DRAFT = "Draft"
    ACTIVE = "Active"


class QuestionKind(enum.StrEnum):
    CHOICE = "Choice"
    OPEN = "Open"


class Grader(enum.StrEnum):
    SELF = "Self"
    CHATGPT = "ChatGPT"


def _enum(enum_cls: type[enum.StrEnum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda enum_: [member.value for member in enum_],
    )


class LearningGoal(Base):
    __tablename__ = "learning_goals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[GoalStatus] = mapped_column(
        _enum(GoalStatus, "learning_goal_status"), nullable=False, default=GoalStatus.DRAFT
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_learning_goals_owner_created", "owner_id", "created_at"),)


class LearningSkill(Base):
    __tablename__ = "learning_skills"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    learning_goal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_goals.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Order in the map ChatGPT sent; prerequisites always come earlier.
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (Index("ix_learning_skills_goal_position", "learning_goal_id", "position"),)


class LearningSkillPrerequisite(Base):
    __tablename__ = "learning_skill_prerequisites"

    learning_skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("learning_skills.id", ondelete="CASCADE"),
        primary_key=True,
    )
    prerequisite_learning_skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("learning_skills.id", ondelete="CASCADE"),
        primary_key=True,
    )

    __table_args__ = (
        CheckConstraint(
            "learning_skill_id <> prerequisite_learning_skill_id",
            name="ck_learning_skill_prerequisites_not_self",
        ),
    )


class SkillQuestion(Base):
    __tablename__ = "skill_questions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    learning_skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_skills.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[QuestionKind] = mapped_column(
        _enum(QuestionKind, "skill_question_kind"), nullable=False
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    # Choice only: the options and the index of the correct one.
    options: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    correct_option_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Open only: one point per item.
    rubric: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    # The material section this question draws on, snapshotted when the test
    # was written (ADR 0012): material_id, material_title, section,
    # section_title, excerpt.
    citation: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (Index("ix_skill_questions_skill_position", "learning_skill_id", "position"),)


class SkillAttempt(Base):
    __tablename__ = "skill_attempts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    learning_skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_skills.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[AttemptStatus] = mapped_column(
        _enum(AttemptStatus, "skill_attempt_status"), nullable=False
    )
    # Who grades this attempt's open answers, chosen once per test.
    grader: Mapped[Grader] = mapped_column(_enum(Grader, "skill_grader"), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    max_points: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_skill_attempts_skill_created", "learning_skill_id", "created_at"),
        CheckConstraint("points BETWEEN 0 AND max_points", name="ck_skill_attempts_points"),
    )


class SkillAnswer(Base):
    """One answer of an attempt, with its question copied in."""

    __tablename__ = "skill_answers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    skill_attempt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("skill_attempts.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[QuestionKind] = mapped_column(
        _enum(QuestionKind, "skill_question_kind"), nullable=False
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    correct_option_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rubric: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    citation: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    chosen_option_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Open only. The ticks that count, and who set them.
    rubric_ticks: Mapped[list[bool] | None] = mapped_column(JSONB, nullable=True)
    evaluated_by: Mapped[Grader | None] = mapped_column(
        _enum(Grader, "skill_grader"), nullable=True
    )
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ChatGPT's own ticks and feedback, kept unchanged even after an override.
    chatgpt_ticks: Mapped[list[bool] | None] = mapped_column(JSONB, nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_skill_answers_attempt_position", "skill_attempt_id", "position"),)
