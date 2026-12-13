"""SA-70 — Equivalence request: the candidate's files and the subjects extracted from them.

Three tables: the request (one draft at a time per candidate), the uploaded PDF files with
their extraction state, and the subjects found in them, which the candidate can correct. The
values found by the extraction are kept next to the corrected ones (`extracted_values`).
States are text with a check constraint, so SA-71 and SA-72 can add theirs easily.
The API may delete files and subjects of a draft, never the request itself.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels = None
depends_on = None


def _moments() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "equivalence_requests",
        _id(),
        sa.Column("candidate_id", sa.Uuid(), nullable=False),
        sa.Column("target_program_id", sa.Uuid()),
        sa.Column("origin_institution", sa.String(200)),
        sa.Column("origin_program", sa.String(200)),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        *_moments(),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted')", name=op.f("ck_equivalence_requests_status")
        ),
        sa.CheckConstraint(
            "status = 'draft' OR submitted_at IS NOT NULL",
            name=op.f("ck_equivalence_requests_submitted_at"),
        ),
        sa.ForeignKeyConstraint(
            ["candidate_id"],
            ["candidates.id"],
            name=op.f("fk_equivalence_requests_candidate_id_candidates"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_program_id"],
            ["programs.id"],
            name=op.f("fk_equivalence_requests_target_program_id_programs"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_requests")),
    )
    op.create_index(
        op.f("ix_equivalence_requests_candidate_id"), "equivalence_requests", ["candidate_id"]
    )
    op.create_index(
        op.f("ix_equivalence_requests_target_program_id"),
        "equivalence_requests",
        ["target_program_id"],
    )
    op.create_index(
        "uq_equivalence_requests_one_draft",
        "equivalence_requests",
        ["candidate_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )

    op.create_table(
        "equivalence_files",
        _id(),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("storage_uri", sa.String(500), nullable=False),
        sa.Column("content_hash", sa.CHAR(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.SmallInteger()),
        sa.Column("extraction_status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("extraction_error", sa.Text()),
        sa.Column("extracted_at", sa.DateTime(timezone=True)),
        *_moments(),
        sa.CheckConstraint(
            "kind IN ('transcript', 'syllabus')", name=op.f("ck_equivalence_files_kind")
        ),
        sa.CheckConstraint(
            "extraction_status IN ('pending', 'running', 'succeeded', 'failed')",
            name=op.f("ck_equivalence_files_extraction"),
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            name=op.f("fk_equivalence_files_request_id_equivalence_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_files")),
    )
    op.create_index(op.f("ix_equivalence_files_request_id"), "equivalence_files", ["request_id"])

    op.create_table(
        "equivalence_courses",
        _id(),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid()),
        sa.Column("source_page", sa.SmallInteger()),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("code", sa.String(50)),
        sa.Column("study_year", sa.SmallInteger()),
        sa.Column("semester", sa.SmallInteger()),
        sa.Column("credits", sa.Numeric(5, 2)),
        sa.Column("hours", sa.Numeric(6, 1)),
        sa.Column("grade", sa.Numeric(5, 2)),
        sa.Column("grade_scale", sa.Numeric(5, 2)),
        sa.Column("description", sa.Text()),
        sa.Column("origin", sa.String(20), server_default="extracted", nullable=False),
        sa.Column("extracted_values", postgresql.JSONB()),
        *_moments(),
        sa.CheckConstraint(
            "origin IN ('extracted', 'corrected', 'added')",
            name=op.f("ck_equivalence_courses_origin"),
        ),
        sa.CheckConstraint(
            "study_year BETWEEN 1 AND 8", name=op.f("ck_equivalence_courses_study_year")
        ),
        sa.CheckConstraint(
            "semester BETWEEN 1 AND 16", name=op.f("ck_equivalence_courses_semester")
        ),
        sa.CheckConstraint("credits >= 0", name=op.f("ck_equivalence_courses_credits")),
        sa.CheckConstraint("hours >= 0", name=op.f("ck_equivalence_courses_hours")),
        sa.CheckConstraint("grade_scale > 0", name=op.f("ck_equivalence_courses_grade_scale")),
        sa.CheckConstraint(
            "grade >= 0 AND (grade_scale IS NULL OR grade <= grade_scale)",
            name=op.f("ck_equivalence_courses_grade"),
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["equivalence_requests.id"],
            name=op.f("fk_equivalence_courses_request_id_equivalence_requests"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_file_id"],
            ["equivalence_files.id"],
            name=op.f("fk_equivalence_courses_source_file_id_equivalence_files"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equivalence_courses")),
    )
    op.create_index(
        op.f("ix_equivalence_courses_request_id"), "equivalence_courses", ["request_id"]
    )
    op.create_index(
        op.f("ix_equivalence_courses_source_file_id"), "equivalence_courses", ["source_file_id"]
    )

    # Deletion stays restricted (0003): a candidate may only remove a file or a subject of a
    # request still in draft; the request itself is kept.
    op.execute("GRANT DELETE ON equivalence_files, equivalence_courses TO smartcampus_app")


def downgrade() -> None:
    op.drop_table("equivalence_courses")
    op.drop_table("equivalence_files")
    op.drop_table("equivalence_requests")
