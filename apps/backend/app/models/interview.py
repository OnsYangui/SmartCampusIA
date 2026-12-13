"""SA-78 — Interview question bank and evaluation criteria, specific to each programme."""

import uuid
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk
from app.models.enums import publication_status, question_difficulty


class InterviewQuestion(Timestamped, Base):
    """A question the intelligent interview may ask for a programme, with its reference answer."""

    __tablename__ = "interview_questions"
    __table_args__ = (
        # Lets a criterion point at a question of the same programme only.
        UniqueConstraint("id", "program_id"),
        CheckConstraint("char_length(btrim(text)) > 0", name="text_not_blank"),
        CheckConstraint(
            "char_length(btrim(reference_answer)) > 0", name="reference_answer_not_blank"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    program_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    topic: Mapped[str | None] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    reference_answer: Mapped[str] = mapped_column(Text)
    difficulty: Mapped[str] = mapped_column(question_difficulty, server_default="medium")
    status: Mapped[str] = mapped_column(publication_status, server_default="draft", index=True)
    is_active: Mapped[bool] = mapped_column(server_default=sql("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class EvaluationCriterion(Timestamped, Base):
    """A grading criterion of a programme, or of one of its questions, with its weight (%)."""

    __tablename__ = "evaluation_criteria"
    __table_args__ = (
        ForeignKeyConstraint(
            ["question_id", "program_id"],
            ["interview_questions.id", "interview_questions.program_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("weight > 0 AND weight <= 100", name="weight"),
        CheckConstraint("char_length(btrim(label)) > 0", name="label_not_blank"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    program_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    question_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    label: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    status: Mapped[str] = mapped_column(publication_status, server_default="draft", index=True)
    is_active: Mapped[bool] = mapped_column(server_default=sql("true"))
