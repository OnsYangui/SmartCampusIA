"""SA-80 — Skills report of a completed interview.

One report per interview: the score and level computed by the backend from the agent's grading
of each answer, the strengths and difficulties, and the answers that could not be graded
reliably (kept in `evaluations` with their reason, never counted in the score).

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "interview_reports",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("overall_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("level", sa.String(20), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("strengths", postgresql.JSONB(), nullable=False),
        sa.Column("difficulties", postgresql.JSONB(), nullable=False),
        sa.Column("criteria", postgresql.JSONB(), nullable=False),
        sa.Column("evaluations", postgresql.JSONB(), nullable=False),
        sa.Column("unreliable_count", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("generated_by", sa.Uuid(), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
        sa.CheckConstraint(
            "level IN ('insuffisant', 'moyen', 'bon', 'excellent', 'indetermine')",
            name=op.f("ck_interview_reports_level"),
        ),
        sa.CheckConstraint(
            "overall_score >= 0 AND overall_score <= 100",
            name=op.f("ck_interview_reports_overall_score"),
        ),
        sa.CheckConstraint(
            "(level = 'indetermine') = (overall_score IS NULL)",
            name=op.f("ck_interview_reports_score_when_graded"),
        ),
        sa.CheckConstraint(
            "unreliable_count >= 0", name=op.f("ck_interview_reports_unreliable_count")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["interview_sessions.id"],
            name=op.f("fk_interview_reports_session_id_interview_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["generated_by"],
            ["users.id"],
            name=op.f("fk_interview_reports_generated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_reports")),
        sa.UniqueConstraint("session_id", name=op.f("uq_interview_reports_session_id")),
    )
    op.create_index(
        op.f("ix_interview_reports_generated_by"), "interview_reports", ["generated_by"]
    )


def downgrade() -> None:
    op.drop_table("interview_reports")  
