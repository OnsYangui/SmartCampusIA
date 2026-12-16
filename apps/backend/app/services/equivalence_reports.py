"""SA-72 — Report of the equivalence request and final decision of the academic manager.

The report is recorded by the pre-analysis (SA-71): it gathers the request, the subjects as the
candidate corrected them (with what the extraction found), and the results of the comparison,
track by track. It is « à examiner » (to_review) until the academic manager of the target
programme's institution validates or refuses it (RM-09). The decision is final, signed (who,
when, why) and written in the audit log. The model never decides.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, IncompleteError
from app.core.security import Principal
from app.models import (
    AuditLog,
    Candidate,
    EquivalenceAnalysis,
    EquivalenceReport,
    EquivalenceRequest,
    Program,
    User,
)
from app.services import equivalence_comparison as comparison
from app.services.equivalences import courses_of, require_active_consent

TO_REVIEW, VALIDATED, REFUSED = "to_review", "validated", "refused"


@dataclass(frozen=True)
class ReportFilters:
    status: str | None = None
    program_id: uuid.UUID | None = None
    q: str | None = None


def _query(principal: Principal) -> Select:
    """Reports of the manager's institution (the institution of the target programme)."""
    return (
        select(EquivalenceReport, EquivalenceRequest, Candidate, User.email, Program)
        .join(EquivalenceRequest, EquivalenceRequest.id == EquivalenceReport.request_id)
        .join(Candidate, Candidate.id == EquivalenceRequest.candidate_id)
        .outerjoin(User, User.id == Candidate.user_id)
        .join(Program, Program.id == EquivalenceRequest.target_program_id)
        .where(Program.institution_id == principal.institution_id)
    )


def _contains(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _candidate(candidate: Candidate, email: str | None) -> dict[str, Any]:
    return {
        "id": candidate.id,
        "first_name": candidate.first_name,
        "last_name": candidate.last_name,
        "email": email,
    }


def _best(analysis: EquivalenceAnalysis) -> dict[str, Any] | None:
    """The track with the highest indicative rate."""
    if not analysis.summary:
        return None
    best = max(analysis.summary, key=lambda track: track["rate"])
    return {
        "track_code": best["track_code"],
        "track_name": best["track_name"],
        "rate": best["rate"],
    }


def list_reports(
    session: Session, principal: Principal, filters: ReportFilters, offset: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    """The reports, those to examine first, then the most recently updated."""
    query = _query(principal)
    if filters.status:
        query = query.where(EquivalenceReport.status == filters.status)
    if filters.program_id:
        query = query.where(Program.id == filters.program_id)
    if filters.q:
        pattern = _contains(filters.q)
        query = query.where(
            or_(
                *(
                    column.ilike(pattern, escape="\\")
                    for column in (
                        Candidate.first_name,
                        Candidate.last_name,
                        User.email,
                        EquivalenceRequest.origin_institution,
                    )
                )
            )
        )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(
            (EquivalenceReport.status == TO_REVIEW).desc(),
            EquivalenceReport.updated_at.desc(),
            EquivalenceReport.id,
        )
        .offset(offset)
        .limit(limit)
    ).all()
    analyses = {
        analysis.id: analysis
        for analysis in session.scalars(
            select(EquivalenceAnalysis).where(
                EquivalenceAnalysis.id.in_([row[0].analysis_id for row in rows])
            )
        )
    }
    items = [
        {
            "request_id": request.id,
            "status": report.status,
            "candidate": _candidate(candidate, email),
            "origin_institution": request.origin_institution,
            "program": program,
            "best_track": _best(analyses[report.analysis_id]),
            "submitted_at": request.submitted_at,
            "analysed_at": analyses[report.analysis_id].created_at,
            "decided_at": report.decided_at,
        }
        for report, request, candidate, email, program in rows
    ]
    return items, total


def get_report(
    session: Session, principal: Principal, request_id: uuid.UUID
) -> EquivalenceReport | None:
    """A report of the manager's institution; any other one is reported as missing (404)."""
    row = session.execute(
        _query(principal).where(EquivalenceReport.request_id == request_id)
    ).first()
    return row[0] if row else None


def view_report(session: Session, report: EquivalenceReport) -> dict[str, Any]:
    """The whole report: request, candidate, corrected subjects, results and decision."""
    request = session.get_one(EquivalenceRequest, report.request_id)
    candidate = session.get_one(Candidate, request.candidate_id)
    email = session.scalar(select(User.email).where(User.id == candidate.user_id))
    analysis = session.get_one(EquivalenceAnalysis, report.analysis_id)
    courses = courses_of(session, request)
    decided_by = session.get(User, report.decided_by) if report.decided_by else None
    return {
        "request_id": request.id,
        "status": report.status,
        "candidate": _candidate(candidate, email),
        "origin_institution": request.origin_institution,
        "origin_program": request.origin_program,
        "program": session.get(Program, request.target_program_id),
        "submitted_at": request.submitted_at,
        "updated_at": report.updated_at,
        "best_track": _best(analysis),
        "courses": courses,
        "corrected_courses": sum(course.origin != "extracted" for course in courses),
        "analysis": comparison.view_analysis(session, analysis, courses),
        "decision": None
        if report.status == TO_REVIEW
        else {
            "status": report.status,
            "decided_at": report.decided_at,
            "decided_by": decided_by.email if decided_by else None,
            "comment": report.decision_comment,
        },
    }


def decide(
    session: Session,
    principal: Principal,
    report: EquivalenceReport,
    status: str,
    comment: str | None,
) -> EquivalenceReport:
    """Validates or refuses the report: final, a refusal says why."""
    request = session.get_one(EquivalenceRequest, report.request_id)
    require_active_consent(session, request.candidate_id, lock=True)  # E3-B4a
    if report.status != TO_REVIEW:
        raise ConflictError("La décision a déjà été prise sur ce dossier : elle est définitive")
    if status == REFUSED and not comment:
        raise IncompleteError("Indiquez le motif du refus", ["comment"])
    report.status = status
    report.decided_by = principal.user_id
    report.decided_at = datetime.now(UTC)
    report.decision_comment = comment
    session.add(
        AuditLog(
            entity_type="equivalence_request",
            entity_id=report.request_id,
            action=status,
            actor_type="human",
            actor_user_id=principal.user_id,
            reason=comment,
            details={"analysis_id": str(report.analysis_id)},
        )
    )
    session.commit()
    return report
