"""SA-78 — Interview question bank and evaluation criteria, specific to each programme.

SA-79 adds the interview sessions and answers, SA-80 the evaluation report of an interview.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk
from app.models.enums import interview_status, publication_status, question_difficulty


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


class InterviewSession(Timestamped, Base):
    """SA-79 — One run of the interactive interview of an application.

    The questions are drawn once, when the interview starts, and kept in order in `question_ids`;
    `current_index` is the position of the next question to ask, so a candidate who leaves can
    resume exactly where they stopped.
    """

    __tablename__ = "interview_sessions"
    __table_args__ = (
        CheckConstraint("cardinality(question_ids) > 0", name="has_questions"),
        CheckConstraint(
            "current_index >= 0 AND current_index <= cardinality(question_ids)",
            name="index_in_range",
        ),
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)", name="completion_date"
        ),
        # One interview at a time per application.
        Index(
            "uq_interview_sessions_one_open",
            "application_id",
            unique=True,
            postgresql_where=sql("status = 'in_progress'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="RESTRICT"), index=True
    )
    program_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(interview_status, server_default="in_progress", index=True)
    question_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()))
    current_index: Mapped[int] = mapped_column(Integer, server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InterviewAnswer(Timestamped, Base):
    """SA-79 — An answer of the candidate, with the question as it was asked.

    Append-only: an answer is never edited. The wording of the question is copied because a
    bank entry that is edited goes back to draft and changes under the answers already given.
    """

    __tablename__ = "interview_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "position"),
        UniqueConstraint("session_id", "question_id"),
        CheckConstraint("position >= 0", name="position"),
        CheckConstraint("char_length(btrim(answer_text)) > 0", name="answer_not_blank"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="RESTRICT"), index=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_questions.id", ondelete="RESTRICT"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question_text: Mapped[str] = mapped_column(Text)
    answer_text: Mapped[str] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class InterviewReport(Timestamped, Base):
    """SA-80 — The skills report of a completed interview.

    Each answer is compared by the agent with the reference answer, on the published criteria
    of its question and of the programme; the backend computes the scores and the synthesis.
    `evaluations` keeps one entry per answer, in the order asked, with `reliable` false and a
    reason when the answer could not be graded reliably: those answers never count in the score.
    """

    __tablename__ = "interview_reports"
    __table_args__ = (
        CheckConstraint(
            "level IN ('insuffisant', 'moyen', 'bon', 'excellent', 'indetermine')", name="level"
        ),
        CheckConstraint("overall_score >= 0 AND overall_score <= 100", name="overall_score"),
        CheckConstraint(
            "(level = 'indetermine') = (overall_score IS NULL)", name="score_when_graded"
        ),
        CheckConstraint("unreliable_count >= 0", name="unreliable_count"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="RESTRICT"), unique=True
    )
    # None when no answer could be graded reliably (level « indetermine »).
    overall_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    level: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(Text)
    strengths: Mapped[list[str]] = mapped_column(JSONB)
    difficulties: Mapped[list[str]] = mapped_column(JSONB)
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    evaluations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    unreliable_count: Mapped[int] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(String(100))
    generated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
