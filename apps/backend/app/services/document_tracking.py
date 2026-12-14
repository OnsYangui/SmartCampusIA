"""SA-94 — Follow-up of the indexing of the official documents.

Reads only: the synchronisations (SA-14 §3) say where each document stands in the vector store,
and the audit log holds the decisions taken on it. Together they give its update history.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.errors import ConflictError
from app.core.security import Principal
from app.models import AuditLog, Document, DocumentSync, User


def last_syncs(
    session: Session, document_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, DocumentSync]:
    """The latest synchronisation of each document, in one query (same order as the worker)."""
    if not document_ids:
        return {}
    rank = (
        func.row_number()
        .over(
            partition_by=DocumentSync.document_id,
            order_by=(DocumentSync.document_version.desc(), DocumentSync.created_at.desc()),
        )
        .label("rank")
    )
    ranked = select(DocumentSync, rank).where(DocumentSync.document_id.in_(document_ids)).subquery()
    latest = aliased(DocumentSync, ranked)
    rows = session.scalars(select(latest).where(ranked.c.rank == 1))
    return {sync.document_id: sync for sync in rows}


def attach_last_syncs(session: Session, documents: Sequence[Document]) -> None:
    """Sets `last_sync` on each document, read by DocumentOut."""
    found = last_syncs(session, [document.id for document in documents])
    for document in documents:
        document.last_sync = found.get(document.id)


@dataclass(frozen=True)
class HistoryEvent:
    kind: str  # "sync" (a run of the indexing) or "decision" (a person acted on the document)
    at: datetime
    version: int | None
    action: str  # sync: its status; decision: approve, publish, reject, confirm, new_version...
    trigger: str | None = None
    fragments_count: int | None = None
    error_message: str | None = None
    embedding_model: str | None = None
    actor_email: str | None = None
    reason: str | None = None


def history(session: Session, document_id: uuid.UUID, limit: int = 50) -> list[HistoryEvent]:
    """Runs and decisions of one document, newest first."""
    syncs = session.execute(
        select(DocumentSync, User.email)
        .outerjoin(User, User.id == DocumentSync.requested_by)
        .where(DocumentSync.document_id == document_id)
        .order_by(DocumentSync.created_at.desc())
        .limit(limit)
    )
    decisions = session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "document", AuditLog.entity_id == document_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    events = [
        HistoryEvent(
            kind="sync",
            at=sync.finished_at or sync.started_at or sync.created_at,
            version=sync.document_version,
            action=sync.status,
            trigger=sync.trigger_type,
            fragments_count=sync.fragments_count,
            error_message=sync.error_message,
            embedding_model=sync.embedding_model,
            actor_email=email,
        )
        for sync, email in syncs
    ]
    events += [
        HistoryEvent(
            kind="decision",
            at=log.created_at,
            version=(log.details or {}).get("version"),
            action=log.action,
            actor_email=email,
            reason=log.reason,
        )
        for log, email in decisions
    ]
    events.sort(key=lambda event: event.at, reverse=True)
    return events[:limit]


# Retrying (the only write of this module)
def retry_indexing(
    session: Session, principal: Principal, document: Document, embedding_model: str
) -> DocumentSync:
    """Queues a new run for a document whose latest run failed (SA-94).

    Same rule as `indexing.queue_reindex(mode="failed")`, for one document and with the name of
    the manager who asked: a new version number, the same file, trigger "update".
    """
    if document.status != "active":
        raise ConflictError("Un document archivé ne peut pas être réindexé")
    last = last_syncs(session, [document.id]).get(document.id)
    if last is None or last.status != "failed":
        raise ConflictError("Seul un traitement en échec peut être relancé")
    sync = DocumentSync(
        document_id=document.id,
        document_version=max(document.version, last.document_version) + 1,
        trigger_type="update",
        status="pending",
        embedding_model=embedding_model,
        # A web page's address is not a file: its last collected PDF is indexed again.
        source_uri=document.source_uri if document.source_type == "pdf" else last.source_uri,
        requested_by=principal.user_id,
    )
    session.add(sync)
    session.add(
        AuditLog(
            entity_type="document",
            entity_id=document.id,
            action="retry_indexing",
            actor_type="human",
            actor_user_id=principal.user_id,
            details={"version": sync.document_version, "failed_error": last.error_message},
        )
    )
    session.commit()
    session.refresh(sync)
    return sync


# Dashboard
@dataclass(frozen=True)
class RecentRun:
    document_id: uuid.UUID
    title: str
    version: int
    status: str
    trigger: str
    fragments_count: int | None
    error_message: str | None
    at: datetime


def summary(
    session: Session, institution_id: uuid.UUID | None, recent_limit: int = 8
) -> tuple[dict[str, int], list[RecentRun], list[RecentRun]]:
    """Counts by state of the latest run, the documents whose latest run failed, recent runs.

    Active documents only; `institution_id` limits everything to one institution (a manager).
    """
    documents = select(Document.id, Document.title).where(Document.status == "active")
    if institution_id is not None:
        documents = documents.where(Document.institution_id == institution_id)
    titles = {row.id: row.title for row in session.execute(documents)}
    latest = last_syncs(session, list(titles))
    counts = {"succeeded": 0, "running": 0, "pending": 0, "failed": 0, "never": 0}
    for document_id in titles:
        sync = latest.get(document_id)
        counts[sync.status if sync else "never"] += 1

    def run(sync: DocumentSync) -> RecentRun:
        return RecentRun(
            document_id=sync.document_id,
            title=titles[sync.document_id],
            version=sync.document_version,
            status=sync.status,
            trigger=sync.trigger_type,
            fragments_count=sync.fragments_count,
            error_message=sync.error_message,
            at=sync.finished_at or sync.started_at or sync.created_at,
        )

    failures = sorted(
        (run(sync) for sync in latest.values() if sync.status == "failed"),
        key=lambda item: item.at,
        reverse=True,
    )
    recent_rows = session.scalars(
        select(DocumentSync)
        .where(DocumentSync.document_id.in_(list(titles)))
        .order_by(func.coalesce(DocumentSync.finished_at, DocumentSync.created_at).desc())
        .limit(recent_limit)
    )
    return counts, failures, [run(sync) for sync in recent_rows]
