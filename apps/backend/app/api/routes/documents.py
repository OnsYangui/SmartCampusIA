"""SA-41 — management of the official documents of the RAG corpus.

Reserved to academic managers (their own institution) and administrators (SA-5 §3). Without
SA-28 authentication every route answers 401; a document outside the manager's institution
answers 404 so its existence is not revealed.
"""

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app import indexing_worker
from app.api.pagination import Page, PageDep
from app.api.security import CatalogManagerDep, SettingsDep, require_catalog_manager
from app.core.db import SessionDep
from app.models import Document
from app.schemas.documents import (
    Category,
    DocumentOut,
    DocumentReview,
    DocumentUpdate,
    HistoryEventOut,
)
from app.services import document_tracking
from app.services import documents as service
from app.services.document_storage import InvalidDocumentError
from app.services.documents import DocumentFilters, StorageConfig

router = APIRouter(
    prefix="/documents", tags=["documents"], dependencies=[Depends(require_catalog_manager)]
)

DocumentStatus = Annotated[str, Query(pattern="^(active|archived)$")]
PdfFile = Annotated[UploadFile, File(description="Fichier PDF officiel")]


def _storage(settings: SettingsDep) -> StorageConfig:
    return StorageConfig(
        root=settings.documents_dir,
        max_bytes=settings.document_max_bytes,
        embedding_model=settings.embedding_model,
    )


StorageDep = Annotated[StorageConfig, Depends(_storage)]


def _document(
    session: SessionDep, principal: CatalogManagerDep, document_id: uuid.UUID
) -> Document:
    document = service.get_document(session, principal, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    return document


DocumentDep = Annotated[Document, Depends(_document)]


def _out(session: Session, document: Document) -> DocumentOut:
    """The document with its latest indexing run (SA-94)."""
    document_tracking.attach_last_syncs(session, [document])
    return DocumentOut.model_validate(document)


def _unprocessable(error: InvalidDocumentError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))


@router.post("", status_code=status.HTTP_201_CREATED)
def upload_document(
    session: SessionDep,
    principal: CatalogManagerDep,
    storage: StorageDep,
    file: PdfFile,
    title: Annotated[str, Form(min_length=1, max_length=200)],
    institution_id: Annotated[uuid.UUID | None, Form()] = None,
    program_id: Annotated[uuid.UUID | None, Form()] = None,
    category: Annotated[Category, Form()] = "autre",
) -> DocumentOut:
    """Stores a PDF and queues its indexing. An administrator must give `institution_id`."""
    target = institution_id or principal.institution_id
    if target is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "institution_id est obligatoire")
    try:
        document = service.create_document(
            session,
            principal,
            storage,
            upload=file.file,
            title=title,
            institution_id=target,
            program_id=program_id,
            category=category,
        )
    except InvalidDocumentError as error:
        raise _unprocessable(error) from None
    indexing_worker.wake()
    return _out(session, document)


@router.get("")
def list_documents(
    session: SessionDep,
    principal: CatalogManagerDep,
    page: PageDep,
    institution_id: Annotated[uuid.UUID | None, Query()] = None,
    program_id: Annotated[uuid.UUID | None, Query()] = None,
    document_status: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    available: Annotated[bool, Query()] = False,
    category: Annotated[Category | None, Query()] = None,
) -> Page[DocumentOut]:
    filters = DocumentFilters(institution_id, program_id, document_status, available, category)
    items, total = service.list_documents(session, principal, filters, page.offset, page.size)
    document_tracking.attach_last_syncs(session, items)
    return Page.of(DocumentOut, items, total, page)


@router.get("/{document_id}")
def get_document(session: SessionDep, document: DocumentDep) -> DocumentOut:
    return _out(session, document)


@router.get("/{document_id}/history")
def document_history(session: SessionDep, document: DocumentDep) -> list[HistoryEventOut]:
    """SA-94 — indexing runs and decisions on the document, newest first (50 at most)."""
    events = document_tracking.history(session, document.id)
    return [HistoryEventOut.model_validate(event) for event in events]


@router.post("/{document_id}/reindex", status_code=status.HTTP_202_ACCEPTED)
def retry_indexing(
    session: SessionDep,
    principal: CatalogManagerDep,
    settings: SettingsDep,
    document: DocumentDep,
) -> DocumentOut:
    """SA-94 — requeues a document whose latest indexing failed.

    Authorised managers only: the router admits academic managers (their institution, else 404)
    and administrators.
    """
    document_tracking.retry_indexing(session, principal, document, settings.embedding_model)
    indexing_worker.wake()
    return _out(session, document)


@router.put("/{document_id}")
def update_document(
    session: SessionDep, principal: CatalogManagerDep, document: DocumentDep, body: DocumentUpdate
) -> DocumentOut:
    try:
        optional = {"valid_from", "valid_until", "review_due", "owner"}
        extra = body.model_dump(include=optional & body.model_fields_set)
        if body.category is not None:
            extra["category"] = body.category
        updated = service.update_document(
            session, principal, document, body.title, body.program_id, extra
        )
    except InvalidDocumentError as error:
        raise _unprocessable(error) from None
    return _out(session, updated)


@router.post("/{document_id}/versions", status_code=status.HTTP_201_CREATED)
def publish_new_version(
    session: SessionDep,
    principal: CatalogManagerDep,
    storage: StorageDep,
    document: DocumentDep,
    file: PdfFile,
) -> DocumentOut:
    """Replaces the file by a new version and queues its indexing."""
    try:
        updated = service.publish_new_version(
            session, principal, storage, document, upload=file.file
        )
    except InvalidDocumentError as error:
        raise _unprocessable(error) from None
    indexing_worker.wake()
    return _out(session, updated)


@router.post("/{document_id}/review")
def review_document(
    session: SessionDep, principal: CatalogManagerDep, document: DocumentDep, body: DocumentReview
) -> DocumentOut:
    """Approve, publish, reject, or record the institution's confirmation."""
    try:
        updated = service.review_document(
            session,
            principal,
            document,
            body.action,
            reason=body.reason,
            confirmed_by=body.confirmed_by,
        )
    except InvalidDocumentError as error:
        raise _unprocessable(error) from None
    return _out(session, updated)


@router.get("/{document_id}/file")
def read_for_review(
    session: SessionDep, settings: SettingsDep, document: DocumentDep
) -> FileResponse:
    """The indexed PDF of the current version, for the staff who review it."""
    found = service.indexed_file(
        session, settings.documents_dir, document.id, document.version, staff=True
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune version indexée à relire")
    return FileResponse(
        found[0],
        media_type="application/pdf",
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_document(
    session: SessionDep, principal: CatalogManagerDep, document: DocumentDep
) -> Response:
    """Archives the document (status = archived); it is never physically deleted (SA-14)."""
    service.archive_document(session, principal, document)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
