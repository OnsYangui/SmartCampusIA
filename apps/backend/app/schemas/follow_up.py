"""SA-97 — Response bodies of the academic manager's follow-up board (read only)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.applications import ApplicationOut, ProgramChoice

ApplicationStatus = Literal[
    "BROUILLON",
    "PREINSCRIT",
    "QCM_TERMINE",
    "ORIENTATION_VALIDEE",
    "ENTRETIEN_PLANIFIE",
    "ENTRETIEN_REALISE",
    "COMPLEMENT_DEMANDE",
    "ADMIS",
    "REFUSE",
    "INSCRIT",
    "ABANDONNE",
]
CandidateStatus = Literal["VISITEUR", "EN_PROFILAGE", "ORIENTE", "ABANDONNE"]
RecommendationStatus = Literal["proposed", "validated", "adjusted"]
AppointmentStatus = Literal["proposed", "accepted", "declined", "cancelled", "done"]
AppointmentPeriod = Literal["upcoming", "past", "all"]


class AppointmentBrief(BaseModel):
    """An interview appointment as the academic manager sees it: no interviewer observations."""

    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None
    status: str
    result: str | None  # admitted, refused, more_info


class RecommendationBrief(BaseModel):
    id: uuid.UUID
    program: ProgramChoice
    score: Decimal | None
    status: str
    justification: str


class ApplicationRow(BaseModel):
    id: uuid.UUID
    candidate_id: uuid.UUID
    status: str
    first_name: str | None
    last_name: str | None
    email: str | None
    phone: str | None
    program: ProgramChoice | None
    missing_fields: list[str]  # filled for a draft only
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    appointment: AppointmentBrief | None


class TransitionOut(BaseModel):
    from_state: str | None
    to_state: str
    # The role of the person who acted (candidate, academic_manager…), else agent or system.
    actor: str
    reason: str | None
    created_at: datetime


class ApplicationDetail(ApplicationOut):
    candidate_id: uuid.UUID
    preferred_language: str | None
    preferred_subjects: list[str] | None
    interests: list[str] | None
    career_goals: str | None
    campaign_name: str | None
    consent_version: str | None
    consent_accepted_at: datetime | None
    recommendation: RecommendationBrief | None
    appointments: list[AppointmentBrief]
    history: list[TransitionOut]


class ProfileRow(BaseModel):
    candidate_id: uuid.UUID
    reference: str  # short id shown for an anonymous visitor
    status: str
    first_name: str | None
    last_name: str | None
    preferred_language: str | None
    bac_section: str | None
    bac_average: Decimal | None
    last_activity_at: datetime
    recommendation: RecommendationBrief
    application_status: str | None  # None: not pre-registered in this institution


class AppointmentRow(AppointmentBrief):
    application_id: uuid.UUID
    application_status: str
    first_name: str | None
    last_name: str | None
    program: ProgramChoice


class FollowUpSummary(BaseModel):
    by_status: dict[str, int]
    submitted: int
    drafts: int
    profiles: int
    appointments: int
    upcoming_interviews: int
    next_interview_at: datetime | None
