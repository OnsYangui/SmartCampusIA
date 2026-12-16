"""SA-97 — Follow-up board of the academic manager: profiles, applications, appointments.

Read only. Everything is limited to the programmes of the manager's institution (RM-09, SA-5):
a draft without a chosen programme belongs to no institution yet, so it is not listed. The
interview appointments (tables of SA-13, managed by SA-75) are shown without the interviewer's
observations, which the academic manager may not read (SA-5).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.security import Principal
from app.models import (
    AdmissionCampaign,
    Application,
    Appointment,
    Candidate,
    Consent,
    InterviewSlot,
    Profile,
    Program,
    Recommendation,
    StateTransition,
    User,
)
from app.services import applications

DRAFT = applications.DRAFT
# An appointment that still holds a slot or took place; declined and cancelled ones do not.
SCHEDULED = ("proposed", "accepted", "done")
UPCOMING = ("proposed", "accepted")


@dataclass(frozen=True)
class ApplicationFilters:
    status: str | None = None
    program_id: uuid.UUID | None = None
    q: str | None = None
    appointment: bool | None = None  # True: with a scheduled appointment, False: without
    since: date | None = None


@dataclass(frozen=True)
class ProfileFilters:
    status: str | None = None
    bac_section: str | None = None
    program_id: uuid.UUID | None = None
    recommendation: str | None = None


@dataclass(frozen=True)
class AppointmentFilters:
    period: str = "all"  # upcoming, past or all
    status: str | None = None
    program_id: uuid.UUID | None = None
    q: str | None = None


# E3-B5a — Shown to the staff as empty once the candidate withdrew the consent: they are no longer
# needed to follow the dossier and, together, they could single the person out. State, programme,
# campaign, transitions, appointments, scores and every count stay.
MASKED_AFTER_WITHDRAWAL = (
    "preferred_language",
    "preferred_subjects",
    "interests",
    "career_goals",
    "bac_section",
    "bac_average",
    "bac_year",
)


def _withdrawn_candidates() -> ColumnElement[bool]:
    return exists().where(Consent.candidate_id == Candidate.id, Consent.withdrawn_at.is_not(None))


def _withdrawn_among(session: Session, candidate_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not candidate_ids:
        return set()
    return set(
        session.scalars(
            select(Consent.candidate_id).where(
                Consent.candidate_id.in_(candidate_ids), Consent.withdrawn_at.is_not(None)
            )
        )
    )


def _in_scope(principal: Principal) -> ColumnElement[bool]:
    """The programme belongs to the manager's institution."""
    return Program.institution_id == principal.institution_id


def _contains(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _matches(term: str, *columns: Any) -> ColumnElement[bool]:
    pattern = _contains(term)
    return or_(*(column.ilike(pattern, escape="\\") for column in columns))


def _page(session: Session, query: Select, offset: int, limit: int) -> tuple[list[Any], int]:
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    return list(session.execute(query.offset(offset).limit(limit)).all()), total or 0


def _appointment(appointment: Appointment, slot: InterviewSlot) -> dict[str, Any]:
    return {
        "id": appointment.id,
        "starts_at": slot.starts_at,
        "ends_at": slot.ends_at,
        "location": slot.location,
        "status": appointment.status,
        "result": appointment.result,
    }


def _main_appointments(session: Session, application_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """For each application, its latest scheduled appointment, else its latest one."""
    if not application_ids:
        return {}
    rows = session.execute(
        select(Appointment, InterviewSlot)
        .join(InterviewSlot, InterviewSlot.id == Appointment.slot_id)
        .where(Appointment.application_id.in_(application_ids))
        .order_by(
            Appointment.application_id,
            case((Appointment.status.in_(SCHEDULED), 0), else_=1),
            InterviewSlot.starts_at.desc(),
        )
    )
    found: dict[uuid.UUID, dict] = {}
    for appointment, slot in rows:
        found.setdefault(appointment.application_id, _appointment(appointment, slot))
    return found


# Applications
def _has_appointment() -> ColumnElement[bool]:
    return exists().where(
        Appointment.application_id == Application.id, Appointment.status.in_(SCHEDULED)
    )


def list_applications(
    session: Session, principal: Principal, filters: ApplicationFilters, offset: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    query = (
        select(Application, Candidate, Program, User.email)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .join(Program, Program.id == Application.program_id)
        .outerjoin(User, User.id == Candidate.user_id)
        .where(_in_scope(principal))
    )
    if filters.status:
        query = query.where(Application.status == filters.status)
    if filters.program_id:
        query = query.where(Application.program_id == filters.program_id)
    if filters.q:
        query = query.where(
            _matches(
                filters.q, Candidate.first_name, Candidate.last_name, Candidate.phone, User.email
            )
        )
    if filters.appointment is not None:
        query = query.where(_has_appointment() if filters.appointment else ~_has_appointment())
    if filters.since:
        start = datetime.combine(filters.since, time.min, tzinfo=UTC)
        query = query.where(
            func.coalesce(Application.submitted_at, Application.updated_at) >= start
        )

    rows, total = _page(
        session, query.order_by(Application.updated_at.desc(), Application.id), offset, limit
    )
    appointments = _main_appointments(session, [application.id for application, *_ in rows])
    items = [
        {
            "id": application.id,
            "candidate_id": candidate.id,
            "status": application.status,
            "first_name": candidate.first_name,
            "last_name": candidate.last_name,
            "email": email,
            "phone": candidate.phone,
            "program": program,
            "missing_fields": applications.missing_fields(session, application)
            if application.status == DRAFT
            else [],
            "created_at": application.created_at,
            "updated_at": application.updated_at,
            "submitted_at": application.submitted_at,
            "appointment": appointments.get(application.id),
        }
        for application, candidate, program, email in rows
    ]
    return items, total


def get_application(
    session: Session, principal: Principal, application_id: uuid.UUID
) -> Application | None:
    """An application of the manager's institution; any other one is reported as missing."""
    return session.scalar(
        select(Application)
        .join(Program, Program.id == Application.program_id)
        .where(Application.id == application_id, _in_scope(principal))
    )


def _recommendation(recommendation: Recommendation, program: Program) -> dict[str, Any]:
    return {
        "id": recommendation.id,
        "program": program,
        "score": recommendation.score,
        "status": recommendation.status,
        "justification": recommendation.justification,
    }


def _history(session: Session, application: Application) -> list[dict[str, Any]]:
    """The candidate's states before the application, then those of this application."""
    rows = session.execute(
        select(StateTransition, User.role)
        .outerjoin(User, User.id == StateTransition.actor_user_id)
        .where(
            StateTransition.candidate_id == application.candidate_id,
            or_(
                StateTransition.application_id.is_(None),
                StateTransition.application_id == application.id,
            ),
        )
        .order_by(StateTransition.created_at.desc(), StateTransition.id.desc())
    )
    return [
        {
            "from_state": transition.from_state,
            "to_state": transition.to_state,
            "actor": role if transition.actor_type == "human" and role else transition.actor_type,
            "reason": transition.reason,
            "created_at": transition.created_at,
        }
        for transition, role in rows
    ]


def application_detail(session: Session, application: Application) -> dict[str, Any]:
    candidate = session.get_one(Candidate, application.candidate_id)
    profile = session.scalar(select(Profile).where(Profile.candidate_id == candidate.id))
    program = session.get_one(Program, application.program_id)
    consent = session.get(Consent, application.consent_id) if application.consent_id else None
    campaign = (
        session.get(AdmissionCampaign, application.campaign_id) if application.campaign_id else None
    )
    recommendation = session.scalar(
        select(Recommendation)
        .where(
            Recommendation.candidate_id == candidate.id,
            Recommendation.program_id == program.id,
            Recommendation.is_active,
        )
        .order_by(Recommendation.created_at.desc())
        .limit(1)
    )
    appointments = session.execute(
        select(Appointment, InterviewSlot)
        .join(InterviewSlot, InterviewSlot.id == Appointment.slot_id)
        .where(Appointment.application_id == application.id)
        .order_by(InterviewSlot.starts_at.desc())
    )
    detail = {
        **applications.view(session, application),
        "candidate_id": candidate.id,
        "preferred_language": candidate.preferred_language,
        "preferred_subjects": getattr(profile, "preferred_subjects", None),
        "interests": getattr(profile, "interests", None),
        "career_goals": getattr(profile, "career_goals", None),
        "campaign_name": campaign.name if campaign else None,
        "consent_version": consent.text_version if consent else None,
        "consent_accepted_at": consent.accepted_at if consent else None,
        "recommendation": _recommendation(recommendation, program) if recommendation else None,
        "appointments": [_appointment(item, slot) for item, slot in appointments],
        "history": _history(session, application),
    }
    if candidate.id in _withdrawn_among(session, [candidate.id]):
        detail.update(dict.fromkeys(MASKED_AFTER_WITHDRAWAL))
    return detail


# Profiles identified by the assistant
def _profiles_query(principal: Principal, filters: ProfileFilters) -> Select:
    """One row per candidate: their best active recommendation towards the institution."""
    ranked = (
        select(
            Recommendation.id,
            Recommendation.candidate_id,
            func.row_number()
            .over(
                partition_by=Recommendation.candidate_id,
                order_by=(
                    Recommendation.score.desc().nulls_last(),
                    Recommendation.created_at.desc(),
                ),
            )
            .label("rank"),
        )
        .join(Program, Program.id == Recommendation.program_id)
        .where(Recommendation.is_active, _in_scope(principal))
    )
    if filters.program_id:
        ranked = ranked.where(Recommendation.program_id == filters.program_id)
    if filters.recommendation:
        ranked = ranked.where(Recommendation.status == filters.recommendation)
    best = ranked.subquery()

    query = (
        select(Candidate, Profile, Recommendation, Program)
        .join(best, and_(best.c.candidate_id == Candidate.id, best.c.rank == 1))
        .join(Recommendation, Recommendation.id == best.c.id)
        .join(Program, Program.id == Recommendation.program_id)
        .outerjoin(Profile, Profile.candidate_id == Candidate.id)
    )
    if filters.status:
        query = query.where(Candidate.status == filters.status)
    if filters.bac_section:  # a masked value must not be found through the filter
        query = query.where(Profile.bac_section == filters.bac_section, ~_withdrawn_candidates())
    return query


def _application_statuses(
    session: Session, principal: Principal, candidate_ids: list[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """The latest application of each candidate in the institution."""
    if not candidate_ids:
        return {}
    rows = session.execute(
        select(Application.candidate_id, Application.status)
        .join(Program, Program.id == Application.program_id)
        .where(Application.candidate_id.in_(candidate_ids), _in_scope(principal))
        .order_by(Application.candidate_id, Application.created_at.desc())
    )
    found: dict[uuid.UUID, str] = {}
    for candidate_id, status in rows:
        found.setdefault(candidate_id, status)
    return found


def list_profiles(
    session: Session, principal: Principal, filters: ProfileFilters, offset: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    query = _profiles_query(principal, filters).order_by(
        Candidate.last_activity_at.desc(), Candidate.id
    )
    rows, total = _page(session, query, offset, limit)
    statuses = _application_statuses(session, principal, [candidate.id for candidate, *_ in rows])
    withdrawn = _withdrawn_among(session, [candidate.id for candidate, *_ in rows])
    items = [
        {
            "candidate_id": candidate.id,
            "reference": f"#{str(candidate.id)[:8]}",
            "status": candidate.status,
            "first_name": candidate.first_name,
            "last_name": candidate.last_name,
            "preferred_language": None
            if candidate.id in withdrawn
            else candidate.preferred_language,
            "bac_section": None
            if candidate.id in withdrawn
            else getattr(profile, "bac_section", None),
            "bac_average": None
            if candidate.id in withdrawn
            else getattr(profile, "bac_average", None),
            "last_activity_at": candidate.last_activity_at,
            "recommendation": _recommendation(recommendation, program),
            "application_status": statuses.get(candidate.id),
        }
        for candidate, profile, recommendation, program in rows
    ]
    return items, total


# Appointments
def _appointments_query(principal: Principal, *columns: Any) -> Select:
    selected = columns or (Appointment, InterviewSlot, Application, Candidate, Program)
    return (
        select(*selected)
        .select_from(Appointment)
        .join(InterviewSlot, InterviewSlot.id == Appointment.slot_id)
        .join(Application, Application.id == Appointment.application_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .join(Program, Program.id == Application.program_id)
        .where(_in_scope(principal))
    )


def list_appointments(
    session: Session, principal: Principal, filters: AppointmentFilters, offset: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    now = datetime.now(UTC)
    query = _appointments_query(principal)
    if filters.period == "upcoming":
        query = query.where(InterviewSlot.ends_at >= now).order_by(InterviewSlot.starts_at)
    elif filters.period == "past":
        query = query.where(InterviewSlot.ends_at < now).order_by(InterviewSlot.starts_at.desc())
    else:
        query = query.order_by(InterviewSlot.starts_at.desc())
    if filters.status:
        query = query.where(Appointment.status == filters.status)
    if filters.program_id:
        query = query.where(Application.program_id == filters.program_id)
    if filters.q:
        query = query.where(_matches(filters.q, Candidate.first_name, Candidate.last_name))

    rows, total = _page(session, query.order_by(Appointment.id), offset, limit)
    items = [
        {
            **_appointment(appointment, slot),
            "application_id": application.id,
            "application_status": application.status,
            "first_name": candidate.first_name,
            "last_name": candidate.last_name,
            "program": program,
        }
        for appointment, slot, application, candidate, program in rows
    ]
    return items, total


# Counters of the board
def summary(session: Session, principal: Principal) -> dict[str, Any]:
    by_status = {
        status: number
        for status, number in session.execute(
            select(Application.status, func.count())
            .join(Program, Program.id == Application.program_id)
            .where(_in_scope(principal))
            .group_by(Application.status)
        )
    }
    upcoming = _appointments_query(principal, InterviewSlot.starts_at).where(
        Appointment.status.in_(UPCOMING), InterviewSlot.starts_at >= datetime.now(UTC)
    )
    scheduled = _appointments_query(principal, Appointment.id).where(
        Appointment.status.in_(SCHEDULED)
    )
    profiles = _profiles_query(principal, ProfileFilters())

    def count(query: Select) -> int:
        return session.scalar(select(func.count()).select_from(query.subquery())) or 0

    return {
        "by_status": by_status,
        "submitted": sum(number for status, number in by_status.items() if status != DRAFT),
        "drafts": by_status.get(DRAFT, 0),
        "profiles": count(profiles),
        "appointments": count(scheduled),
        "upcoming_interviews": count(upcoming),
        "next_interview_at": session.scalar(upcoming.order_by(InterviewSlot.starts_at).limit(1)),
    }
