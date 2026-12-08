"""SA-43 / SA-46 — Indexing of the official documents into pgvector (SA-14 §3).

A pending synchronisation is claimed (`FOR UPDATE SKIP LOCKED`, so several workers never take
the same one), then processed without holding any transaction: text, fragments, embeddings.
The result is published in one transaction that locks the document: new fragments become current,
the previous ones stop being searched, `documents.version` moves on. Search therefore never sees a
half-indexed document, and a failure leaves the previous version in use.

- Unusable file or answer → `failed` with its message (permanent, a new version is needed).
- Embedding service down → back to `pending` with the reason, retried at the next run.
- Worker stopped in the middle → `running` older than the stale delay goes back to `pending`.

Each pass also catches up on what the queue missed (SA-48): an active document never queued, or
last indexed with another embedding model, gets a synchronisation. And it repairs (SA-50) current
fragments left on an archived document or an old version, which search must never return.

A claim is identified by its `started_at`: if a slow run was declared stale and claimed again, the
first worker no longer owns it and drops its result instead of publishing over the second one.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from app.models import Document, DocumentFragment, DocumentSync
from app.services.chunking import Chunk, chunk_pages
from app.services.embeddings import EmbeddingError, EmbeddingUnavailableError
from app.services.text_extraction import ExtractionError, extract_pages

logger = logging.getLogger(__name__)

Outcome = Literal["succeeded", "failed", "retry", "superseded"]
Requeue = Literal["all", "failed", "outdated"]
MAX_ERROR_CHARS = 1000


class Embedder(Protocol):
    model: str

    def __call__(self, texts: Sequence[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class IndexingConfig:
    documents_dir: Path
    max_pages: int
    chunk_max_chars: int
    chunk_overlap_chars: int
    stale_after: timedelta


class SyncSuperseded(Exception):
    """Another worker claimed this synchronisation again; this run must not write anything."""


class SyncAbandoned(Exception):
    """The document changed while it was being indexed; its result must not be published."""


# Claiming
def recover_stale(session: Session, stale_after: timedelta) -> int:
    """Puts back in the queue the synchronisations of a worker that stopped mid-way."""
    result = session.execute(
        update(DocumentSync)
        .where(
            DocumentSync.status == "running",
            DocumentSync.started_at < func.now() - stale_after,
        )
        .values(
            status="pending",
            started_at=None,
            error_message="Indexation interrompue, relancée automatiquement",
        )
    )
    session.commit()
    return result.rowcount


def claim_next(session: Session) -> DocumentSync | None:
    sync = session.scalar(
        select(DocumentSync)
        .where(DocumentSync.status == "pending")
        .order_by(DocumentSync.created_at, DocumentSync.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if sync is None:
        session.rollback()
        return None
    sync.status = "running"
    sync.started_at = datetime.now(UTC)  # also the claim token
    session.commit()
    return sync


# Processing
def _reusable_vectors(
    session: Session, document_id: uuid.UUID, version: int, model: str
) -> dict[str, list[float]]:
    """Embeddings of the current version, when made by the same model: unchanged text is free."""
    same_model = session.scalar(
        select(DocumentSync.id).where(
            DocumentSync.document_id == document_id,
            DocumentSync.document_version == version,
            DocumentSync.status == "succeeded",
            DocumentSync.embedding_model == model,
        )
    )
    if same_model is None:
        return {}
    rows = session.execute(
        select(
            DocumentFragment.section_title,
            DocumentFragment.content,
            DocumentFragment.embedding,
        ).where(
            DocumentFragment.document_id == document_id,
            DocumentFragment.document_version == version,
        )
    )
    return {
        Chunk(0, 1, title, content).embedding_text(): list(vector)
        for title, content, vector in rows
    }


def _embed(chunks: list[Chunk], known: dict[str, list[float]], embed: Embedder) -> list:
    texts = [chunk.embedding_text() for chunk in chunks]
    missing = sorted({text for text in texts if text not in known})
    computed = dict(zip(missing, embed(missing), strict=True))
    return [known.get(text) or computed[text] for text in texts]


def _claimed(sync_id: uuid.UUID, token: datetime) -> tuple:
    return (
        DocumentSync.id == sync_id,
        DocumentSync.status == "running",
        DocumentSync.started_at == token,
    )


def _publish(
    session: Session, sync: DocumentSync, token: datetime, chunks: list[Chunk], vectors: list
) -> None:
    owned = select(DocumentSync.id).where(*_claimed(sync.id, token)).with_for_update()
    if session.scalar(owned) is None:
        raise SyncSuperseded
    document = session.scalar(
        select(Document).where(Document.id == sync.document_id).with_for_update()
    )
    if document is None or document.status != "active":
        raise SyncAbandoned("Document archivé pendant l'indexation")
    # A new text does not replace the published one before it is published itself. The same file
    # indexed again (model change) is the same content, and takes its place at once.
    served = session.scalar(
        select(DocumentSync.source_uri)
        .where(
            DocumentSync.document_id == document.id,
            DocumentSync.document_version == document.published_version,
        )
        .limit(1)
    )
    # An unrecorded path (before migration 0012) means the document's own file.
    waits = document.published_version is not None and (
        (sync.source_uri or document.source_uri) != (served or document.source_uri)
    )
    if not waits:
        session.execute(
            update(DocumentFragment)
            .where(DocumentFragment.document_id == document.id, DocumentFragment.is_current)
            .values(is_current=False)
        )
        if document.published_version is not None or document.review_state == "published":
            document.published_version = sync.document_version
    session.execute(
        insert(DocumentFragment),
        [
            {
                "document_id": document.id,
                "institution_id": document.institution_id,
                "program_id": document.program_id,
                "document_version": sync.document_version,
                "position": chunk.position,
                "page_number": chunk.page_number,
                "section_title": chunk.section_title,
                "content": chunk.content,
                "embedding": vector,
                "is_current": not waits,
            }
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
    )
    document.version = sync.document_version
    sync.status = "succeeded"
    sync.fragments_count = len(chunks)
    sync.error_message = None
    sync.finished_at = func.now()
    session.commit()


def _finish(
    session: Session, sync_id: uuid.UUID, token: datetime, status: str, message: str
) -> None:
    """Records the outcome, unless another worker has claimed the synchronisation since."""
    session.rollback()
    values: dict = {"status": status, "error_message": message[:MAX_ERROR_CHARS]}
    values |= {"finished_at": func.now()} if status == "failed" else {"started_at": None}
    session.execute(update(DocumentSync).where(*_claimed(sync_id, token)).values(**values))
    session.commit()


def index_sync(
    session: Session, sync: DocumentSync, config: IndexingConfig, embed: Embedder
) -> Outcome:
    """Processes one claimed synchronisation; never raises for a document problem."""
    sync_id, version, token = sync.id, sync.document_version, sync.started_at
    document = session.get(Document, sync.document_id)
    assert document is not None  # foreign key
    path = config.documents_dir / (sync.source_uri or document.source_uri)
    known = _reusable_vectors(session, document.id, document.version, embed.model)
    sync.embedding_model = embed.model  # the model really used, for the model-change rule
    session.commit()  # no transaction stays open during the slow part

    try:
        pages = extract_pages(path, config.max_pages)
        chunks = chunk_pages(pages, config.chunk_max_chars, config.chunk_overlap_chars)
        if not chunks:
            raise ExtractionError("Le PDF ne contient aucun texte exploitable")
        vectors = _embed(chunks, known, embed)
        _publish(session, sync, token, chunks, vectors)
    except SyncSuperseded:
        session.rollback()
        logger.warning("Sync %s was claimed again by another worker; result dropped", sync_id)
        return "superseded"
    except EmbeddingUnavailableError as exc:
        logger.warning("Indexing of sync %s postponed: %s", sync_id, exc)
        _finish(session, sync_id, token, "pending", str(exc))
        return "retry"
    except (ExtractionError, EmbeddingError, SyncAbandoned) as exc:
        logger.info("Indexing of sync %s (version %s) failed: %s", sync_id, version, exc)
        _finish(session, sync_id, token, "failed", str(exc))
        return "failed"
    except Exception as exc:
        logger.exception("Unexpected error while indexing sync %s", sync_id)
        _finish(session, sync_id, token, "failed", f"Erreur interne pendant l'indexation ({exc!r})")
        return "failed"
    logger.info("Sync %s indexed: version %s, %s fragments", sync_id, version, len(chunks))
    return "succeeded"


def run_pending(
    session_factory: Callable[[], Session],
    config: IndexingConfig,
    embed: Embedder,
    limit: int = 20,
) -> Counter[str]:
    """One pass of the worker: at most `limit` documents, stops when the service is down."""
    outcomes: Counter[str] = Counter()
    with session_factory() as session:
        outcomes["recovered"] = recover_stale(session, config.stale_after)
        outcomes["repaired"] = reconcile(session)
        outcomes["queued"] = queue_reindex(session, embed.model, "outdated")
        for _ in range(limit):
            sync = claim_next(session)
            if sync is None:
                break
            outcome = index_sync(session, sync, config, embed)
            outcomes[outcome] += 1
            if outcome == "retry":
                break
    return outcomes


# Consistency
def reconcile(session: Session) -> int:
    """Takes out of the search the current fragments of an archived document or an old version.

    Publication and archiving never leave any; this repairs rows written by hand or by an older
    version of the code, so search can never return a stale vector.
    """
    result = session.execute(
        update(DocumentFragment)
        .where(
            DocumentFragment.is_current,
            DocumentFragment.document_id == Document.id,
            (Document.status != "active") | (DocumentFragment.document_version != Document.version),
        )
        .values(is_current=False)
    )
    session.commit()
    if result.rowcount:
        logger.warning("%s stale current fragments taken out of the search", result.rowcount)
    return result.rowcount


# Requeuing
def queue_reindex(session: Session, embedding_model: str, mode: Requeue = "all") -> int:
    """Queues active documents that have no synchronisation in progress.

    all: every one (model changed by hand); failed: those whose last attempt failed;
    outdated (each pass, SA-48): never queued, or last attempted with another model. A document
    already attempted with the current model is left alone, so a failure is not retried forever.
    """
    in_progress = select(DocumentSync.document_id).where(
        DocumentSync.status.in_(("pending", "running"))
    )
    documents = session.scalars(
        select(Document)
        .where(Document.status == "active", Document.id.not_in(in_progress))
        .order_by(Document.id)
        .with_for_update(skip_locked=True)
    ).all()
    queued = 0
    for document in documents:
        last = session.execute(
            select(
                DocumentSync.status,
                DocumentSync.document_version,
                DocumentSync.embedding_model,
                DocumentSync.source_uri,
            )
            .where(DocumentSync.document_id == document.id)
            .order_by(DocumentSync.document_version.desc(), DocumentSync.created_at.desc())
            .limit(1)
        ).first()
        if mode == "failed" and (last is None or last.status != "failed"):
            continue
        if mode == "outdated" and last is not None and last.embedding_model == embedding_model:
            continue
        session.add(
            DocumentSync(
                document_id=document.id,
                document_version=max(document.version, last.document_version if last else 0) + 1,
                trigger_type="update"
                if mode == "failed"
                else ("upload" if last is None else "model_change"),
                # A web page's address is not a file: its last collected PDF is indexed again.
                source_uri=document.source_uri
                if document.source_type == "pdf" or last is None
                else last.source_uri,
                status="pending",
                embedding_model=embedding_model,
            )
        )
        queued += 1
    session.commit()
    return queued
