"""Official documents of the RAG corpus (SA-41, SA-42).

The file is stored on disk (document_storage), its information in the `documents` table.
An upload or a new version queues a synchronisation (SA-14 §3) for the indexing pipeline.
A document is never physically deleted: removing it archives it and takes its fragments out of
the search, because older answers may still cite them (SA-14 §4).
"""

import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError
from app.core.security import ADMIN, Principal
from app.models import (
    AuditLog,
    Document,
    DocumentFragment,
    DocumentSync,
    Institution,
    MessageCitation,
    Program,
)
from app.models.documents import student_visible
from app.services.catalog import paginate
from app.services.document_storage import InvalidDocumentError, remove_file, save_pdf


@dataclass(frozen=True)
class StorageConfig:
    root: Path
    max_bytes: int
    embedding_model: str


@dataclass(frozen=True)
class DocumentFilters:
    institution_id: uuid.UUID | None = None
    program_id: uuid.UUID | None = None
    status: str | None = None
    available: bool = False  # only what the assistant may use today
    category: str | None = None  # SA-93


# Reading
def _documents_query(principal: Principal, filters: DocumentFilters) -> Select[tuple[Document]]:
    query = select(Document).order_by(Document.created_at.desc(), Document.id)
    if principal.role != ADMIN:
        query = query.where(Document.institution_id == principal.institution_id)
    elif filters.institution_id is not None:
        query = query.where(Document.institution_id == filters.institution_id)
    if filters.program_id is not None:
        query = query.where(Document.program_id == filters.program_id)
    if filters.status is not None:
        query = query.where(Document.status == filters.status)
    if filters.available:
        query = query.where(*student_visible())
        if filters.available:
            query = query.where(*student_visible())
    if filters.category is not None:
        query = query.where(Document.category == filters.category)
    return query


def list_documents(
    session: Session, principal: Principal, filters: DocumentFilters, offset: int, limit: int
) -> tuple[list[Document], int]:
    return paginate(session, _documents_query(principal, filters), offset, limit)


def get_document(session: Session, principal: Principal, document_id: uuid.UUID) -> Document | None:
    """None when absent or outside the manager's institution (404, RM-09)."""
    document = session.get(Document, document_id)
    return document if document and principal.can_manage(document.institution_id) else None


# Rules shared by the writes
def _check_scope(
    session: Session, principal: Principal, institution_id: uuid.UUID, program_id: uuid.UUID | None
) -> None:
    if not principal.can_manage(institution_id):
        raise ForbiddenError("Établissement hors de votre périmètre")
    if session.get(Institution, institution_id) is None:
        raise InvalidDocumentError("Établissement inconnu")
    if program_id is not None:
        program = session.get(Program, program_id)
        if program is None or program.institution_id != institution_id:
            raise InvalidDocumentError("La formation n'appartient pas à cet établissement")


def _refuse_duplicate(
    session: Session, institution_id: uuid.UUID, content_hash: str, document_id: uuid.UUID | None
) -> None:
    existing = session.scalar(
        select(Document.id).where(
            Document.institution_id == institution_id,
            Document.content_hash == content_hash,
            Document.status == "active",
        )
    )
    if existing is None:
        return
    if existing == document_id:
        raise ConflictError("Ce fichier est identique à la version actuelle")
    raise ConflictError("Ce document est déjà enregistré pour cet établissement")


def _queue_sync(
    session: Session,
    document: Document,
    *,
    version: int,
    trigger: str,
    requested_by: uuid.UUID,
    embedding_model: str,
) -> None:
    session.add(
        DocumentSync(
            document_id=document.id,
            document_version=version,
            source_uri=document.source_uri,
            trigger_type=trigger,
            status="pending",
            embedding_model=embedding_model,
            requested_by=requested_by,
        )
    )


# Writing
def create_document(
    session: Session,
    principal: Principal,
    storage: StorageConfig,
    *,
    upload: BinaryIO,
    title: str,
    institution_id: uuid.UUID,
    program_id: uuid.UUID | None,
    category: str = "autre",
) -> Document:
    """Stores the file, records the document and queues its first synchronisation."""
    title = title.strip()
    if not title:
        raise InvalidDocumentError("Le titre est obligatoire")
    _check_scope(session, principal, institution_id, program_id)

    stored = save_pdf(upload, storage.root, institution_id, storage.max_bytes)
    try:
        _refuse_duplicate(session, institution_id, stored.content_hash, None)
        document = Document(
            institution_id=institution_id,
            program_id=program_id,
            title=title,
            category=category,
            source_type="pdf",
            source_uri=stored.source_uri,
            content_hash=stored.content_hash,
            uploaded_by=principal.user_id,
        )
        session.add(document)
        session.flush()
        _queue_sync(
            session,
            document,
            version=1,
            trigger="upload",
            requested_by=principal.user_id,
            embedding_model=storage.embedding_model,
        )
        session.commit()
    except BaseException:
        session.rollback()
        remove_file(storage.root, stored.source_uri)
        raise
    session.refresh(document)
    return document


def update_document(
    session: Session,
    principal: Principal,
    document: Document,
    title: str,
    program_id: uuid.UUID | None,
    extra: dict | None = None,
) -> Document:
    """Changes the title and the program; the fragments follow so the search filters stay right.

    `extra` holds the validity date and the owner when the request names them.
    """
    if document.status == "archived":
        raise ConflictError("Un document archivé ne peut plus être modifié")
    _check_scope(session, principal, document.institution_id, program_id)
    document.title = title
    document.program_id = program_id
    for name, value in (extra or {}).items():
        setattr(document, name, value or None)
    session.execute(
        update(DocumentFragment)
        .where(DocumentFragment.document_id == document.id)
        .values(program_id=program_id)
    )
    session.commit()
    session.refresh(document)
    return document


def publish_new_version(
    session: Session,
    principal: Principal,
    storage: StorageConfig,
    document: Document,
    *,
    upload: BinaryIO,
) -> Document:
    """Replaces the file and queues the indexing of the next version.

    The previous file stays on disk. A synchronisation not started yet is replaced by the new
    one; one already running must finish first (one synchronisation at a time, SA-14).
    """
    if document.status == "archived":
        raise ConflictError("Un document archivé ne peut pas recevoir de nouvelle version")
    if document.source_type == "web_page":
        raise ConflictError("Une page web est mise à jour par l'import des pages officielles")
    running = session.scalar(
        select(DocumentSync.id).where(
            DocumentSync.document_id == document.id, DocumentSync.status == "running"
        )
    )
    if running is not None:
        raise ConflictError("Une indexation est en cours pour ce document, réessayez plus tard")

    stored = save_pdf(upload, storage.root, document.institution_id, storage.max_bytes)
    try:
        _refuse_duplicate(session, document.institution_id, stored.content_hash, document.id)
        last_requested = session.scalar(
            select(func.max(DocumentSync.document_version)).where(
                DocumentSync.document_id == document.id
            )
        )
        session.execute(
            update(DocumentSync)
            .where(DocumentSync.document_id == document.id, DocumentSync.status == "pending")
            .values(
                status="failed",
                error_message="Remplacée par une version plus récente",
                finished_at=func.now(),
            )
        )
        document.source_uri = stored.source_uri
        document.content_hash = stored.content_hash
        _audit(session, principal, document, "new_version", before=document.review_state)
        document.review_state = "pending"  # the published version, if any, stays online
        document.reviewed_by = document.reviewed_at = None
        _queue_sync(
            session,
            document,
            version=max(document.version, last_requested or 0) + 1,
            trigger="update",
            requested_by=principal.user_id,
            embedding_model=storage.embedding_model,
        )
        session.commit()
    except BaseException:
        session.rollback()
        remove_file(storage.root, stored.source_uri)
        raise
    session.refresh(document)
    return document


def archive_document(session: Session, principal: Principal, document: Document) -> Document:
    """Archives the document and removes its fragments from the search; nothing is deleted."""
    if document.status == "archived":
        raise ConflictError("Document déjà archivé")
    _audit(session, principal, document, "archive", before=document.review_state)
    document.status = "archived"
    session.execute(
        update(DocumentFragment)
        .where(DocumentFragment.document_id == document.id)
        .values(is_current=False)
    )
    # A running indexing notices the archive when it publishes and gives up (SA-46).
    session.execute(
        update(DocumentSync)
        .where(DocumentSync.document_id == document.id, DocumentSync.status == "pending")
        .values(status="failed", error_message="Document archivé", finished_at=func.now())
    )
    session.commit()
    session.refresh(document)
    return document


# Review: nothing reaches students before an explicit publication.
REVIEW_ACTIONS = {
    "approve": ({"pending", "rejected", "published"}, "approved"),
    "publish": ({"approved"}, "published"),
    "reject": ({"pending", "approved", "published"}, "rejected"),
}


def _audit(session: Session, principal: Principal, document: Document, action: str, **details):
    session.add(
        AuditLog(
            entity_type="document",
            entity_id=document.id,
            action=action,
            actor_type="human",
            actor_user_id=principal.user_id,
            reason=details.pop("reason", None),
            details={"version": document.version, **details},
        )
    )


def review_document(
    session: Session,
    principal: Principal,
    document: Document,
    action: str,
    *,
    reason: str | None = None,
    confirmed_by: str | None = None,
) -> Document:
    """Records one decision; "publish" switches students to the version just reviewed.

    "reject" refuses a replacement without touching the published version; without a
    replacement it withdraws the document. "confirm" notes the institution's word.
    """
    if document.status == "archived":
        raise ConflictError("Un document archivé ne peut plus être validé")
    if document.version == 0:
        raise ConflictError("Le document doit être indexé avant d'être relu")
    latest = session.scalar(
        select(func.max(DocumentSync.document_version)).where(
            DocumentSync.document_id == document.id
        )
    )
    served = document.published_version
    replaced = served is not None and max(latest or 0, document.version) > served
    before = document.review_state
    if action != "reject" and (latest or 0) > document.version:
        raise ConflictError("La nouvelle version n'est pas encore indexée")
    if action == "confirm":
        if not (confirmed_by or "").strip():
            raise InvalidDocumentError("Indiquez qui a confirmé, au nom de l'établissement")
        if served != document.version:
            raise ConflictError("Publiez la version avant d'enregistrer sa confirmation")
        document.institution_confirmed_on = date.today()
        document.institution_confirmed_by = confirmed_by.strip()
    else:
        allowed, after = REVIEW_ACTIONS[action]
        if before not in allowed:
            raise ConflictError(f"Action impossible depuis l'état « {before} »")
        # Approving a page already online records the review without taking it offline.
        if action == "approve" and before == "published":
            if document.review_basis == "admin":
                raise ConflictError("Ce document est déjà validé et publié")
            after, document.review_basis = "published", "admin"
        document.review_state = after
        document.reviewed_by = principal.user_id
        document.reviewed_at = func.now()
        if action == "publish":
            if served != document.version:
                _serve(session, document)
                document.institution_confirmed_on = document.institution_confirmed_by = None
            document.review_basis = "admin"
        if action == "reject" and not replaced:
            document.published_version = document.review_basis = None
            document.institution_confirmed_on = document.institution_confirmed_by = None
    _audit(
        session,
        principal,
        document,
        action,
        reason=reason,
        before=before,
        after=document.review_state,
        published=document.published_version,
        confirmed_by=document.institution_confirmed_by if action == "confirm" else None,
    )
    session.commit()
    session.refresh(document)
    return document


def _serve(session: Session, document: Document) -> None:
    """Makes the fragments of the latest indexed version the only current ones."""
    own = DocumentFragment.document_id == document.id
    session.execute(update(DocumentFragment).where(own).values(is_current=False))
    session.execute(
        update(DocumentFragment)
        .where(own, DocumentFragment.document_version == document.version)
        .values(is_current=True)
    )
    document.published_version = document.version


def _shown_to_students(version: int):
    """The current version, or one an answer already cited: never a version nobody published."""
    cited = (
        select(MessageCitation.message_id)
        .join(DocumentFragment, DocumentFragment.id == MessageCitation.fragment_id)
        .where(
            DocumentFragment.document_id == Document.id,
            DocumentFragment.document_version == version,
        )
        .correlate(Document)
    )
    return or_(Document.published_version == version, cited.exists())


# Opening a cited version
def indexed_file(
    session: Session, root: Path, document_id: uuid.UUID, version: int, *, staff: bool = False
) -> tuple[Path, str] | None:
    """The PDF of a version that was indexed, of a document still active; None otherwise.

    Only what the assistant can cite is served: never a version still waiting for indexing, a
    failed one or an archived document, and never a path outside the documents folder.
    """
    row = session.execute(
        select(Document.title, DocumentSync.source_uri)
        .join(DocumentSync, DocumentSync.document_id == Document.id)
        .where(
            Document.id == document_id,
            *([] if staff else [*student_visible(), _shown_to_students(version)]),
            DocumentSync.document_version == version,
            DocumentSync.status == "succeeded",
            DocumentSync.source_uri.is_not(None),
        )
        .limit(1)
    ).first()
    if row is None:
        return None
    base = root.resolve()
    path = (base / row.source_uri).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        return None
    return path, row.title
