"""SA-72 — Equivalence reports, for the decision of the academic manager (story SA-69).

GET /equivalence-reports, GET /equivalence-reports/{request_id} and
POST /equivalence-reports/{request_id}/decision. Reserved to academic managers, limited to the
programmes of their institution (RM-09): a report of another institution answers 404 so that
its existence is not revealed. The pre-analysis proposes, the manager decides (validated or
refused, final).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import StringConstraints

from app.api.pagination import Page, PageDep
from app.api.security import Principal, require_roles
from app.core.db import SessionDep
from app.models import EquivalenceReport
from app.schemas.equivalences import DecisionIn, ReportOut, ReportRow, ReportStatus
from app.services import equivalence_reports as service

router = APIRouter(prefix="/equivalence-reports", tags=["equivalences"])

ManagerDep = Annotated[Principal, Depends(require_roles("academic_manager"))]
SearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


def _report(session: SessionDep, principal: ManagerDep, request_id: uuid.UUID) -> EquivalenceReport:
    report = service.get_report(session, principal, request_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rapport introuvable")
    return report


ReportDep = Annotated[EquivalenceReport, Depends(_report)]


@router.get("")
def list_reports(
    session: SessionDep,
    principal: ManagerDep,
    page: PageDep,
    status_: Annotated[ReportStatus | None, Query(alias="status")] = None,
    program_id: uuid.UUID | None = None,
    q: Annotated[SearchTerm | None, Query()] = None,
) -> Page[ReportRow]:
    """The reports of the institution, those to examine first (filter: status=to_review)."""
    filters = service.ReportFilters(status=status_, program_id=program_id, q=q or None)
    rows, total = service.list_reports(session, principal, filters, page.offset, page.size)
    return Page.of(ReportRow, rows, total, page)


@router.get("/{request_id}")
def read_report(report: ReportDep, session: SessionDep) -> ReportOut:
    """The whole report: candidate, corrected subjects, rates per track, missing subjects."""
    return ReportOut.model_validate(service.view_report(session, report), from_attributes=True)


@router.post("/{request_id}/decision")
def decide(
    body: DecisionIn, report: ReportDep, session: SessionDep, principal: ManagerDep
) -> ReportOut:
    """Validates or refuses the request (final: 409 the second time). A refusal needs a reason."""
    service.decide(session, principal, report, body.status, body.comment)
    return ReportOut.model_validate(service.view_report(session, report), from_attributes=True)
