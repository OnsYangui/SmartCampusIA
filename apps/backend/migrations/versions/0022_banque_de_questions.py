"""SA-78 — Interview question bank and evaluation criteria, specific to each programme.

`interview_questions` holds the questions of the intelligent interview with their reference
answer and difficulty. `evaluation_criteria` holds the grading criteria with a weight, either for
the whole programme or for one question (the composite key keeps a criterion on a question of its
own programme). Both follow the catalogue lifecycle (draft, published, archived): nothing is
physically deleted, and only published entries are used by the interview.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels = None
depends_on = None

question_difficulty = postgresql.ENUM(
    "easy", "medium", "hard", name="question_difficulty", create_type=False
)
publication_status = postgresql.ENUM(
    "draft", "published", "archived", name="publication_status", create_type=False
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    question_difficulty.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "interview_questions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("topic", sa.String(length=100), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("reference_answer", sa.Text(), nullable=False),
        sa.Column("difficulty", question_difficulty, server_default="medium", nullable=False),
        sa.Column("status", publication_status, server_default="draft", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "char_length(btrim(text)) > 0", name=op.f("ck_interview_questions_text_not_blank")
        ),
        sa.CheckConstraint(
            "char_length(btrim(reference_answer)) > 0",
            name=op.f("ck_interview_questions_reference_answer_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["program_id"],
            ["programs.id"],
            name=op.f("fk_interview_questions_program_id_programs"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_interview_questions_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_questions")),
        sa.UniqueConstraint("id", "program_id", name=op.f("uq_interview_questions_id_program_id")),
    )
    op.create_index(
        op.f("ix_interview_questions_program_id"), "interview_questions", ["program_id"]
    )
    op.create_index(op.f("ix_interview_questions_status"), "interview_questions", ["status"])

    op.create_table(
        "evaluation_criteria",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("weight", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("status", publication_status, server_default="draft", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "weight > 0 AND weight <= 100", name=op.f("ck_evaluation_criteria_weight")
        ),
        sa.CheckConstraint(
            "char_length(btrim(label)) > 0", name=op.f("ck_evaluation_criteria_label_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["program_id"],
            ["programs.id"],
            name=op.f("fk_evaluation_criteria_program_id_programs"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["question_id", "program_id"],
            ["interview_questions.id", "interview_questions.program_id"],
            name=op.f("fk_evaluation_criteria_question_id_interview_questions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_criteria")),
    )
    op.create_index(
        op.f("ix_evaluation_criteria_program_id"), "evaluation_criteria", ["program_id"]
    )
    op.create_index(
        op.f("ix_evaluation_criteria_question_id"), "evaluation_criteria", ["question_id"]
    )
    op.create_index(op.f("ix_evaluation_criteria_status"), "evaluation_criteria", ["status"])


def downgrade() -> None:
    op.drop_table("evaluation_criteria")
    op.drop_table("interview_questions")
    question_difficulty.drop(op.get_bind(), checkfirst=True)
