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
