"""SA-97 — Follow-up board of the academic manager (BF-10, SA-5: read only, own institution).

GET /follow-up/summary, /follow-up/applications (+ /{id}), /follow-up/profiles and
/follow-up/appointments. Reserved to academic managers: the administrator does not read the
applications (SA-5). An application of another institution answers 404 so that its existence is
not revealed.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import StringConstraints

from app.api.pagination import Page, PageDep
from app.api.security import Principal, require_roles
from app.core.db import SessionDep
from app.schemas.follow_up import (
    ApplicationDetail,
    ApplicationRow,
    ApplicationStatus,
    AppointmentPeriod,
    AppointmentRow,
    AppointmentStatus,
    CandidateStatus,
    FollowUpSummary,
    ProfileRow,
    RecommendationStatus,
)
from app.services import follow_up as service

router = APIRouter(prefix="/follow-up", tags=["follow-up"])

ManagerDep = Annotated[Principal, Depends(require_roles("academic_manager"))]
SearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


@router.get("/summary")
def follow_up_summary(session: SessionDep, principal: ManagerDep) -> FollowUpSummary:
    """Counters of the board: applications by state, profiles, appointments."""
    return FollowUpSummary.model_validate(service.summary(session, principal))


@router.get("/applications")
def list_applications(
    session: SessionDep,
    principal: ManagerDep,
    page: PageDep,
    status_: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    program_id: uuid.UUID | None = None,
    q: Annotated[SearchTerm | None, Query()] = None,
    appointment: bool | None = None,
    since: date | None = None,
) -> Page[ApplicationRow]:
    """Pre-registration requests, the most recently updated first."""
    filters = service.ApplicationFilters(
        status=status_, program_id=program_id, q=q or None, appointment=appointment, since=since
    )
    rows, total = service.list_applications(session, principal, filters, page.offset, page.size)
    return Page.of(ApplicationRow, rows, total, page)


@router.get("/applications/{application_id}")
def read_application(
    application_id: uuid.UUID, session: SessionDep, principal: ManagerDep
) -> ApplicationDetail:
    """The whole application: identity, profile, recommendation, appointments, state history."""
    application = service.get_application(session, principal, application_id)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    return ApplicationDetail.model_validate(service.application_detail(session, application))


@router.get("/profiles")
def list_profiles(
    session: SessionDep,
    principal: ManagerDep,
    page: PageDep,
    status_: Annotated[CandidateStatus | None, Query(alias="status")] = None,
    bac_section: Annotated[SearchTerm | None, Query()] = None,
    program_id: uuid.UUID | None = None,
    recommendation: RecommendationStatus | None = None,
) -> Page[ProfileRow]:
    """Visitors profiled by the assistant and oriented towards the institution."""
    filters = service.ProfileFilters(
        status=status_,
        bac_section=bac_section or None,
        program_id=program_id,
        recommendation=recommendation,
    )
    rows, total = service.list_profiles(session, principal, filters, page.offset, page.size)
    return Page.of(ProfileRow, rows, total, page)


@router.get("/appointments")
def list_appointments(
    session: SessionDep,
    principal: ManagerDep,
    page: PageDep,
    period: AppointmentPeriod = "all",
    status_: Annotated[AppointmentStatus | None, Query(alias="status")] = None,
    program_id: uuid.UUID | None = None,
    q: Annotated[SearchTerm | None, Query()] = None,
) -> Page[AppointmentRow]:
    """Interview appointments of the institution's candidates (read only, SA-75 manages them)."""
    filters = service.AppointmentFilters(
        period=period, status=status_, program_id=program_id, q=q or None
    )
    rows, total = service.list_appointments(session, principal, filters, page.offset, page.size)
    return Page.of(AppointmentRow, rows, total, page)
