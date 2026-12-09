"""T12 — How the assistant behaves, for the academic staff. Aggregates only."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, func, select

from app.api.security import SettingsDep, require_roles
from app.core.db import SessionDep
from app.core.security import Principal
from app.models import ChatTrace, Document, DocumentFragment
from app.services import document_tracking
from app.services.guards import is_injection
from app.services.quality import Issue, SourceText, quality_issues

router = APIRouter(prefix="/stats", tags=["stats"])
StaffDep = Annotated[Principal, Depends(require_roles("admin", "academic_manager"))]


REMINDER_DAYS = 30


class FlaggedDocument(BaseModel):
    id: UUID
    title: str


class AssistantStats(BaseModel):
    days: int
    questions: int
    statuses: dict[str, int]
    errors: dict[str, int]
    guards: dict[str, int]
    p50_ms: int
    p95_ms: int
    flagged_documents: list[FlaggedDocument]  # text addressed to the assistant (T10)


@router.get("/assistant")
def assistant_stats(
    session: SessionDep, staff: StaffDep, days: Annotated[int, Query(ge=1, le=90)] = 7
) -> AssistantStats:
    since = ChatTrace.created_at >= datetime.now(UTC) - timedelta(days=days)
    if staff.institution_id is not None:  # a manager sees their institution's questions only
        since = and_(since, ChatTrace.institution_id == staff.institution_id)

    def counts(column) -> dict[str, int]:
        rows = session.execute(
            select(column, func.count()).where(since, column.is_not(None)).group_by(column)
        )
        return {key: number for key, number in rows}

    duration = ChatTrace.retrieval_ms + ChatTrace.generation_ms
    questions, p50, p95 = session.execute(
        select(
            func.count(),
            func.percentile_cont(0.5).within_group(duration),
            func.percentile_cont(0.95).within_group(duration),
        ).where(since)
    ).one()

    fragments = (
        select(Document.id, Document.title, DocumentFragment.content)
        .join(DocumentFragment, DocumentFragment.document_id == Document.id)
        .where(DocumentFragment.is_current)
    )
    if staff.institution_id is not None:
        fragments = fragments.where(Document.institution_id == staff.institution_id)
    flagged = {row.id: row.title for row in session.execute(fragments) if is_injection(row.content)}
    return AssistantStats(
        days=days,
        questions=questions,
        statuses=counts(ChatTrace.status),
        errors=counts(ChatTrace.error),
        guards=counts(ChatTrace.guard),
        p50_ms=int(p50 or 0),
        p95_ms=int(p95 or 0),
        flagged_documents=[FlaggedDocument(id=i, title=t) for i, t in flagged.items()],
    )


class QualityIssue(BaseModel):
    kind: str
    detail: str


class DocumentQuality(BaseModel):
    id: UUID
    title: str
    version: int
    url: str | None
    issues: list[QualityIssue]


@router.get("/documents")
def document_quality(session: SessionDep, staff: StaffDep) -> list[DocumentQuality]:
    """Active documents worth a look (T16): nothing is changed or removed."""
    query = (
        select(
            Document.id,
            Document.title,
            Document.version,
            Document.source_type,
            Document.source_uri,
            Document.valid_until,
            DocumentFragment.content,
        )
        .join(DocumentFragment, DocumentFragment.document_id == Document.id)
        .where(DocumentFragment.is_current, Document.status == "active")
        .order_by(Document.title, Document.id, DocumentFragment.position)
    )
    if staff.institution_id is not None:
        query = query.where(Document.institution_id == staff.institution_id)
    documents: dict[UUID, dict] = {}
    for row in session.execute(query):
        url = row.source_uri if row.source_type == "web_page" else None
        documents.setdefault(row.id, {"row": row, "url": url, "text": []})["text"].append(
            row.content
        )
    issues = quality_issues(
        [
            SourceText(str(key), d["row"].title, d["url"], " ".join(d["text"]))
            for key, d in documents.items()
        ]
    )
    today = date.today()
    for key, found in documents.items():
        until = found["row"].valid_until
        if until and until < today + timedelta(days=REMINDER_DAYS):
            kind = "expired" if until < today else "expiring"
            issues.setdefault(str(key), []).insert(0, Issue(kind, until.isoformat()))
    return [
        DocumentQuality(
            id=key,
            title=d["row"].title,
            version=d["row"].version,
            url=d["url"],
            issues=[QualityIssue(kind=i.kind, detail=i.detail) for i in issues[str(key)]],
        )
        for key, d in documents.items()
        if str(key) in issues
    ]


class IndexingRun(BaseModel):
    document_id: UUID
    title: str
    version: int
    status: str
    trigger: str
    fragments_count: int | None
    error_message: str | None
    at: datetime


class IndexingSummary(BaseModel):
    embedding_model: str
    counts: dict[str, int]  # succeeded, running, pending, failed, never
    failures: list[IndexingRun]  # documents whose latest run failed, newest first
    recent: list[IndexingRun]  # latest runs of any status


@router.get("/indexing")
def indexing_summary(
    session: SessionDep, staff: StaffDep, settings: SettingsDep
) -> IndexingSummary:
    """SA-94 — where the active documents stand in the vector store (a manager: their own)."""
    counts, failures, recent = document_tracking.summary(session, staff.institution_id)
    return IndexingSummary(
        embedding_model=settings.embedding_model,
        counts=counts,
        failures=[IndexingRun.model_validate(item, from_attributes=True) for item in failures],
        recent=[IndexingRun.model_validate(item, from_attributes=True) for item in recent],
    )
