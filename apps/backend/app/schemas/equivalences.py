"""SA-70 — Request and response bodies of the equivalence request."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.catalog import Schema

FileKind = Literal["transcript", "syllabus"]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Year = Annotated[int, Field(ge=1, le=8)]
Semester = Annotated[int, Field(ge=1, le=16)]
Credits = Annotated[Decimal, Field(ge=0, le=60, decimal_places=2)]
Hours = Annotated[Decimal, Field(ge=0, le=2000, decimal_places=1)]
Grade = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Scale = Annotated[Decimal, Field(gt=0, le=100, decimal_places=2)]


class EquivalenceIn(BaseModel):
    """The request: every field is optional, only the fields sent are saved."""

    target_program_id: uuid.UUID | None = None
    origin_institution: Text200 | None = None
    origin_program: Text200 | None = None


class CourseUpdate(BaseModel):
    """A correction: only the fields sent change; null empties a value (not the name)."""

    name: Name | None = None
    code: Code | None = None
    study_year: Year | None = None
    semester: Semester | None = None
    credits: Credits | None = None
    hours: Hours | None = None
    grade: Grade | None = None
    grade_scale: Scale | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def _name_kept(self) -> "CourseUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("le nom de la matière est obligatoire")
        return self


class CourseIn(CourseUpdate):
    """A subject the extraction missed, added by the candidate."""

    name: Name


class ProgramChoice(Schema):
    id: uuid.UUID
    code: str
    name: str


class FileOut(Schema):
    id: uuid.UUID
    kind: FileKind
    original_name: str
    size_bytes: int
    page_count: int | None
    extraction_status: str  # pending, running, succeeded, failed
    extraction_error: str | None
    extracted_at: datetime | None
    created_at: datetime


class CourseOut(Schema):
    id: uuid.UUID
    name: str
    code: str | None
    study_year: int | None
    semester: int | None
    credits: Decimal | None
    hours: Decimal | None
    grade: Decimal | None
    grade_scale: Decimal | None
    description: str | None
    origin: str  # extracted, corrected (by the candidate) or added (by the candidate)
    source_file_id: uuid.UUID | None
    source_page: int | None
    extracted_values: dict[str, Any] | None


class ReportState(BaseModel):
    """SA-72: where the decision on the request stands, as the candidate sees it."""

    status: Literal["to_review", "validated", "refused"]
    decided_at: datetime | None
    comment: str | None  # the reason of a refusal, or the manager's remark


class EquivalenceOut(BaseModel):
    id: uuid.UUID
    status: str  # draft, submitted, analyzed (SA-71)
    target_program: ProgramChoice | None
    origin_institution: str | None
    origin_program: str | None
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    files: list[FileOut]
    courses: list[CourseOut]
    # Still needed before submitting: target_program_id, transcript, courses.
    missing_fields: list[str]
    report: ReportState | None = None  # SA-72: from the first pre-analysis


# --- SA-71: comparison with the curriculum ------------------------------------------------


class CourseRef(Schema):
    id: uuid.UUID
    name: str
    credits: Decimal | None
    hours: Decimal | None


class MatchOut(BaseModel):
    subject_id: uuid.UUID
    name: str
    study_year: int
    semester: int | None
    credits: Decimal | None
    verdict: Literal["equivalent", "partial", "missing"]
    similarity: Decimal | None  # contents, 0 to 1
    credits_ratio: Decimal | None  # candidate's credits / official credits
    coverage: Decimal  # share of the subject acquired, 0 to 1
    course: CourseRef | None  # the candidate's subject that covers it


class YearRate(BaseModel):
    study_year: int
    rate: float


class TrackOut(BaseModel):
    track_id: uuid.UUID | None
    track_code: str | None
    track_name: str | None
    rate: float  # indicative rate, in %
    basis: Literal["credits", "subjects"]  # what the rate weighs
    total: float
    covered: float
    by_year: list[YearRate]  # the same rate, year by year of the programme
    equivalent: int
    partial: int
    missing: int
    subjects: list[MatchOut]
    missing_subjects: list[str]
    unused_courses: list[CourseRef]  # candidate's subjects that match no official subject


class Thresholds(BaseModel):
    strong: Decimal
    partial: Decimal


class AnalysisOut(BaseModel):
    id: uuid.UUID
    request_id: uuid.UUID
    created_at: datetime
    embedding_model: str
    thresholds: Thresholds
    criteria: dict[str, str]  # how each criterion was used, or why it was not
    tracks: list[TrackOut]


# --- SA-72: report and decision of the academic manager --------------------------------------

ReportStatus = Literal["to_review", "validated", "refused"]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class CandidateBrief(BaseModel):
    id: uuid.UUID
    first_name: str | None
    last_name: str | None
    email: str | None


class BestTrack(BaseModel):
    track_code: str | None
    track_name: str | None
    rate: float  # indicative rate of the best track, in %


class ReportRow(BaseModel):
    request_id: uuid.UUID
    status: ReportStatus
    candidate: CandidateBrief
    origin_institution: str | None
    program: ProgramChoice
    best_track: BestTrack | None
    submitted_at: datetime | None
    analysed_at: datetime
    decided_at: datetime | None


class DecisionOut(BaseModel):
    status: Literal["validated", "refused"]
    decided_at: datetime
    decided_by: str | None  # e-mail of the manager (null if the account was removed)
    comment: str | None


class ReportOut(BaseModel):
    request_id: uuid.UUID
    status: ReportStatus
    candidate: CandidateBrief
    origin_institution: str | None
    origin_program: str | None
    program: ProgramChoice
    submitted_at: datetime | None
    updated_at: datetime  # last pre-analysis recorded, or the decision
    best_track: BestTrack | None
    courses: list[CourseOut]  # as the candidate corrected them; extracted_values: as read
    corrected_courses: int  # subjects corrected or added by the candidate
    analysis: AnalysisOut
    decision: DecisionOut | None


class DecisionIn(BaseModel):
    """The final decision: a refusal needs a reason, a validation may carry a remark."""

    status: Literal["validated", "refused"]
    comment: Comment | None = None
