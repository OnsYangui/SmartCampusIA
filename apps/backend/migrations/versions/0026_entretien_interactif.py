"""SA-79 — Interactive interview: sessions and answers.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels = None
depends_on = None

interview_status = postgresql.ENUM(
    "in_progress", "completed", "abandoned", name="interview_status", create_type=False
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    interview_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("status", interview_status, server_default="in_progress", nullable=False),
        sa.Column("question_ids", postgresql.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("current_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "cardinality(question_ids) > 0", name=op.f("ck_interview_sessions_has_questions")
        ),
        sa.CheckConstraint(
            "current_index >= 0 AND current_index <= cardinality(question_ids)",
            name=op.f("ck_interview_sessions_index_in_range"),
        ),
        sa.CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)",
            name=op.f("ck_interview_sessions_completion_date"),
        ),
        sa.ForeignKeyConstraint(
            ["application_id"],
            ["applications.id"],
            name=op.f("fk_interview_sessions_application_id_applications"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["program_id"],
            ["programs.id"],
            name=op.f("fk_interview_sessions_program_id_programs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_sessions")),
    )
    op.create_index(
        op.f("ix_interview_sessions_application_id"), "interview_sessions", ["application_id"]
    )
    op.create_index(op.f("ix_interview_sessions_program_id"), "interview_sessions", ["program_id"])
    op.create_index(op.f("ix_interview_sessions_status"), "interview_sessions", ["status"])
    op.create_index(
        "uq_interview_sessions_one_open",
        "interview_sessions",
        ["application_id"],
        unique=True,
        postgresql_where=sa.text("status = 'in_progress'"),
    )

    op.create_table(
        "interview_answers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column(
            "answered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *_timestamps(),
        sa.CheckConstraint("position >= 0", name=op.f("ck_interview_answers_position")),
        sa.CheckConstraint(
            "char_length(btrim(answer_text)) > 0",
            name=op.f("ck_interview_answers_answer_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["interview_sessions.id"],
            name=op.f("fk_interview_answers_session_id_interview_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["interview_questions.id"],
            name=op.f("fk_interview_answers_question_id_interview_questions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_answers")),
        sa.UniqueConstraint(
            "session_id", "position", name=op.f("uq_interview_answers_session_id_position")
        ),
        sa.UniqueConstraint(
            "session_id", "question_id", name=op.f("uq_interview_answers_session_id_question_id")
        ),
    )
    op.create_index(op.f("ix_interview_answers_session_id"), "interview_answers", ["session_id"])
    op.create_index(op.f("ix_interview_answers_question_id"), "interview_answers", ["question_id"])


def downgrade() -> None:
    op.drop_table("interview_answers")
    op.drop_table("interview_sessions")
    interview_status.drop(op.get_bind(), checkfirst=True)
