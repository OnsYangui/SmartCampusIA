"""SA-80 — Evaluation of the interview answers and skills report (story SA-77).

GET /interview-reports lists the completed interviews of the institution with their report,
POST /interview-reports/{interview_id} evaluates the answers and generates the report, and
GET /interview-reports/{interview_id} reads it. Reserved to the staff of the programme's
institution (RM-09): another institution's interview answers 404 so that its existence is not
revealed. The agent grades, the backend validates and computes; when the local model is
unreachable the generation answers 503 and stores nothing.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.pagination import Page, PageDep
from app.api.security import Principal, SettingsDep, require_roles
from app.core.db import SessionDep
from app.models import InterviewSession
from app.schemas.interview_reports import InterviewRow, ReportOut
from app.services import interview_evaluation as service
from app.services.chat import LLMResponseError, LLMTimeoutError, LLMUnavailableError
from app.services.llm_gate import Busy

router = APIRouter(prefix="/interview-reports", tags=["interviews"])

StaffDep = Annotated[
    Principal, Depends(require_roles("admin", "academic_manager", "interview_manager"))
]


def _interview(
    session: SessionDep, principal: StaffDep, interview_id: uuid.UUID
) -> InterviewSession:
    interview = service.get_completed_interview(session, principal, interview_id)
    if interview is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entretien terminé introuvable")
    return interview


InterviewDep = Annotated[InterviewSession, Depends(_interview)]


@router.get("")
def list_interviews(
    session: SessionDep, principal: StaffDep, page: PageDep, pending: bool | None = None
) -> Page[InterviewRow]:
    """Completed interviews, latest first; pending=true keeps those without a report."""
    rows, total = service.list_interviews(
        session, principal, pending=pending, offset=page.offset, size=page.size
    )
    return Page.of(InterviewRow, rows, total, page)


@router.post("/{interview_id}", status_code=status.HTTP_201_CREATED)
async def generate_report(
    interview: InterviewDep,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    principal: StaffDep,
    regenerate: bool = False,
) -> ReportOut:
    """Evaluates the answers and generates the report (201), or returns the existing one (200).

    regenerate=true evaluates the answers again and replaces the report.
    """
    try:
        report, created = await service.generate_report(
            session, settings, principal, interview, regenerate=regenerate
        )
    except (LLMUnavailableError, LLMTimeoutError, LLMResponseError, Busy):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Le service d'évaluation (agent IA) ne répond pas : réessayez dans un instant",
        ) from None
    if not created:
        response.status_code = status.HTTP_200_OK
    return ReportOut.model_validate(service.view_report(report))


@router.get("/{interview_id}")
def read_report(interview: InterviewDep, session: SessionDep) -> ReportOut:
    report = service.report_of(session, interview)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport pas encore généré")
    return ReportOut.model_validate(service.view_report(report))
