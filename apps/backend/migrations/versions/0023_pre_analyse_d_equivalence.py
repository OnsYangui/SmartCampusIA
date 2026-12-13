"""SA-71 — Comparison of the candidate's subjects with the engineering curriculum.

Two tables: one analysis per run (kept, the latest is the one shown) with the indicative rate
of each track in `summary`, and one row per official subject compared, with the candidate's
subject that covers it (or none: a missing subject). A request analysed is `analyzed`.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels = None
depends_on = None


def _moments() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _statuses(values: str) -> None:
    name = op.f("ck_equivalence_requests_status")
    op.drop_constraint(name, "equivalence_requests", type_="check")
    op.create_check_constraint(name, "equivalence_requests", f"status IN ({values})")


def upgrade() -> None:
    _statuses("'draft', 'submitted', 'analyzed'")

    op.create_table(
        "equivalence_analyses",
        _id(),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
        sa.Column("strong_threshold", sa.Numeric(3, 2), nullable=False),
        sa.Column("partial_threshold", sa.Numeric(3, 2), nullable=False),
        sa.Column("summary", postgresql.JSONB(), nullable=False),
        *_moments(),
        sa.CheckConstraint(
            "partial_threshold > 0 AND partial_threshold <= strong_threshold "
            "AND strong_threshold <= 1",
            name=op.f("ck_equivalence_analyses_thresholds"),
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            name=op.f("fk_equivalence_analyses_request_id_equivalence_requests"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["program_id"],
            ["programs.id"],
            name=op.f("fk_equivalence_analyses_program_id_programs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_analyses")),
    )
    op.create_index(
        op.f("ix_equivalence_analyses_request_id"), "equivalence_analyses", ["request_id"]
    )
    op.create_index(
        op.f("ix_equivalence_analyses_program_id"), "equivalence_analyses", ["program_id"]
    )

    op.create_table(
        "equivalence_matches",
        _id(),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("track_id", sa.Uuid()),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid()),
        sa.Column("subject_name", sa.String(200), nullable=False),
        sa.Column("study_year", sa.SmallInteger(), nullable=False),
        sa.Column("semester", sa.SmallInteger()),
        sa.Column("subject_credits", sa.Numeric(4, 1)),
        sa.Column("similarity", sa.Numeric(4, 3)),
        sa.Column("credits_ratio", sa.Numeric(5, 2)),
        sa.Column("coverage", sa.Numeric(4, 3), nullable=False),
        sa.Column("verdict", sa.String(20), nullable=False),
        *_moments(),
        sa.CheckConstraint(
            "verdict IN ('equivalent', 'partial', 'missing')",
            name=op.f("ck_equivalence_matches_verdict"),
        ),
        sa.CheckConstraint(
            "coverage BETWEEN 0 AND 1", name=op.f("ck_equivalence_matches_coverage")
        ),
        sa.CheckConstraint(
            "similarity BETWEEN 0 AND 1", name=op.f("ck_equivalence_matches_similarity")
        ),
        sa.CheckConstraint(
            "(verdict = 'missing') = (course_id IS NULL AND coverage = 0)",
            name=op.f("ck_equivalence_matches_missing"),
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["equivalence_analyses.id"],
            name=op.f("fk_equivalence_matches_analysis_id_equivalence_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["program_specialties.id"],
            name=op.f("fk_equivalence_matches_track_id_program_specialties"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_equivalence_matches_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["equivalence_courses.id"],
            name=op.f("fk_equivalence_matches_course_id_equivalence_courses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_matches")),
    )
    for column in ("analysis_id", "track_id", "subject_id", "course_id"):
        op.create_index(op.f(f"ix_equivalence_matches_{column}"), "equivalence_matches", [column])


def downgrade() -> None:
    op.drop_table("equivalence_matches")
    op.drop_table("equivalence_analyses")
    op.execute("UPDATE equivalence_requests SET status = 'submitted' WHERE status = 'analyzed'")
    _statuses("'draft', 'submitted'")
