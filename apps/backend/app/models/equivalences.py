"""SA-70 — Equivalence request of a candidate: files, extracted subjects, corrections.

A candidate opens a request, uploads their transcripts and subject descriptions (PDF), the
subjects found in them are extracted, then the candidate corrects them before submitting.
SA-71 will compare the submitted subjects with the engineering curriculum (`subjects`) and
SA-72 will store the report and the human decision: both build on these three tables.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk

# Same lists as migration 0021. SA-71 and SA-72 add their states to REQUEST_STATUSES.
REQUEST_STATUSES = ("draft", "submitted")
FILE_KINDS = ("transcript", "syllabus")  # relevé de notes, descriptif des matières
EXTRACTION_STATUSES = ("pending", "running", "succeeded", "failed")
COURSE_ORIGINS = ("extracted", "corrected", "added")


def _among(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class EquivalenceRequest(Timestamped, Base):
    __tablename__ = "equivalence_requests"
    __table_args__ = (
        CheckConstraint(_among("status", REQUEST_STATUSES), name="status"),
        CheckConstraint("status = 'draft' OR submitted_at IS NOT NULL", name="submitted_at"),
        # A candidate works on one draft at a time.
        Index(
            "uq_equivalence_requests_one_draft",
            "candidate_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    # Engineering programme the subjects will be compared with (SA-71).
    target_program_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    origin_institution: Mapped[str | None] = mapped_column(String(200))
    origin_program: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), server_default="draft")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EquivalenceFile(Timestamped, Base):
    __tablename__ = "equivalence_files"
    __table_args__ = (
        CheckConstraint(_among("kind", FILE_KINDS), name="kind"),
        CheckConstraint(_among("extraction_status", EXTRACTION_STATUSES), name="extraction"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    original_name: Mapped[str] = mapped_column(String(255))
    storage_uri: Mapped[str] = mapped_column(String(500))  # relative to EQUIVALENCES_DIR
    content_hash: Mapped[str] = mapped_column(CHAR(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int | None] = mapped_column(SmallInteger)
    extraction_status: Mapped[str] = mapped_column(String(20), server_default="pending")
    extraction_error: Mapped[str | None] = mapped_column(Text)
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EquivalenceCourse(Timestamped, Base):
    """One subject studied by the candidate, as extracted then corrected."""

    __tablename__ = "equivalence_courses"
    __table_args__ = (
        CheckConstraint(_among("origin", COURSE_ORIGINS), name="origin"),
        CheckConstraint("study_year BETWEEN 1 AND 8", name="study_year"),
        CheckConstraint("semester BETWEEN 1 AND 16", name="semester"),
        CheckConstraint("credits >= 0", name="credits"),
        CheckConstraint("hours >= 0", name="hours"),
        CheckConstraint("grade_scale > 0", name="grade_scale"),
        CheckConstraint(
            "grade >= 0 AND (grade_scale IS NULL OR grade <= grade_scale)", name="grade"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), index=True
    )
    # Kept when the file is removed, if the candidate corrected the subject.
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("equivalence_files.id", ondelete="SET NULL"), index=True
    )
    source_page: Mapped[int | None] = mapped_column(SmallInteger)
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(50))
    study_year: Mapped[int | None] = mapped_column(SmallInteger)
    semester: Mapped[int | None] = mapped_column(SmallInteger)
    credits: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    grade: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    grade_scale: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    description: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(20), server_default="extracted")
    # What the extraction found, unchanged: the candidate's corrections stay visible (SA-72).
    extracted_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
