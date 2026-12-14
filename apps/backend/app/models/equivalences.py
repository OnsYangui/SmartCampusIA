"""SA-70 — Equivalence request of a candidate: files, extracted subjects, corrections.

A candidate opens a request, uploads their transcripts and subject descriptions (PDF), the
subjects found in them are extracted, then the candidate corrects them before submitting.
SA-71 will compare the submitted subjects with the engineering curriculum (`subjects`) and
SA-72 stores the report and the human decision: both build on these three tables.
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

# Same lists as migrations 0021, 0023 (requests, verdicts) and 0025 (reports).
REQUEST_STATUSES = ("draft", "submitted", "analyzed")
FILE_KINDS = ("transcript", "syllabus")  # relevé de notes, descriptif des matières
EXTRACTION_STATUSES = ("pending", "running", "succeeded", "failed")
COURSE_ORIGINS = ("extracted", "corrected", "added")
VERDICTS = ("equivalent", "partial", "missing")  # SA-71
REPORT_STATUSES = ("to_review", "validated", "refused")  # SA-72: à examiner, validé, refusé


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


class EquivalenceAnalysis(Timestamped, Base):
    """SA-71 — One comparison of the submitted subjects with the target curriculum.

    Each run is kept (the latest is the one shown); SA-72 builds the report and the human
    decision on it. `summary` gives, per track of the programme, the indicative rate.
    """

    __tablename__ = "equivalence_analyses"
    __table_args__ = (
        CheckConstraint(
            "partial_threshold > 0 AND partial_threshold <= strong_threshold "
            "AND strong_threshold <= 1",
            name="thresholds",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), index=True
    )
    program_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    embedding_model: Mapped[str] = mapped_column(String(100))
    strong_threshold: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    partial_threshold: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    # [{track_id, track_code, track_name, rate, basis, total, covered, by_year, equivalent,
    #   partial, missing}]: one entry per track (one entry, track_id null, without tracks).
    summary: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class EquivalenceMatch(Timestamped, Base):
    """One official subject of one track and the candidate's subject that covers it, if any."""

    __tablename__ = "equivalence_matches"
    __table_args__ = (
        CheckConstraint(_among("verdict", VERDICTS), name="verdict"),
        CheckConstraint("coverage BETWEEN 0 AND 1", name="coverage"),
        CheckConstraint("similarity BETWEEN 0 AND 1", name="similarity"),
        CheckConstraint(
            "(verdict = 'missing') = (course_id IS NULL AND coverage = 0)", name="missing"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_analyses.id", ondelete="CASCADE"), index=True
    )
    # The track compared (null: common core of a programme without tracks).
    track_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("program_specialties.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("equivalence_courses.id", ondelete="CASCADE"), index=True
    )
    # The official subject as it was compared (the catalogue may change afterwards).
    subject_name: Mapped[str] = mapped_column(String(200))
    study_year: Mapped[int] = mapped_column(SmallInteger)
    semester: Mapped[int | None] = mapped_column(SmallInteger)
    subject_credits: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    similarity: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))  # contents (bge-m3)
    credits_ratio: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # candidate / official
    coverage: Mapped[Decimal] = mapped_column(Numeric(4, 3))  # share of the subject acquired
    verdict: Mapped[str] = mapped_column(String(20))


class EquivalenceReport(Timestamped, Base):
    """SA-72 — The report of a request: its latest pre-analysis and the manager's decision.

    One report per request, created by the first pre-analysis (« à examiner ») and pointed at
    each new one while nobody has decided. The academic manager then validates or refuses it:
    the decision is final, so the request can no longer be analysed again.
    """

    __tablename__ = "equivalence_reports"
    __table_args__ = (
        CheckConstraint(_among("status", REPORT_STATUSES), name="status"),
        CheckConstraint("(status = 'to_review') = (decided_at IS NULL)", name="decided_at"),
        CheckConstraint("status <> 'refused' OR decision_comment IS NOT NULL", name="reason"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), unique=True
    )
    # The results the report presents (the analysis rows never change once written).
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_analyses.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), server_default="to_review")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_comment: Mapped[str | None] = mapped_column(Text)
