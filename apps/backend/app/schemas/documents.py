"""Request and response bodies of document management (SA-41)."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.catalog import Schema

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# SA-93 — the same list as DOCUMENT_CATEGORIES (app/models/documents.py).
Category = Literal[
    "reglement", "fiche_formation", "frais", "calendrier", "admission", "faq", "autre"
]


class DocumentUpdate(BaseModel):
    title: Title
    program_id: uuid.UUID | None = None  # empty: the document concerns the whole institution
    # Left out: unchanged. Sent as null: cleared.
    valid_until: date | None = None
    valid_from: date | None = None
    review_due: date | None = None
    owner: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    category: Category | None = None  # left out or null: unchanged


class DocumentReview(BaseModel):
    action: Literal["approve", "publish", "reject", "confirm"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    # For "confirm": the person who confirmed on behalf of the institution.
    confirmed_by: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None


class SyncOut(Schema):
    """One run of the indexing (SA-94): where the document stands in the vector store."""

    id: uuid.UUID
    document_version: int
    trigger_type: str
    status: str  # pending, running, succeeded or failed
    embedding_model: str
    fragments_count: int | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class HistoryEventOut(Schema):
    """One line of a document's update history (SA-94)."""

    kind: Literal["sync", "decision"]
    at: datetime
    version: int | None
    action: str
    trigger: str | None
    fragments_count: int | None
    error_message: str | None
    embedding_model: str | None
    actor_email: str | None
    reason: str | None


class DocumentOut(Schema):
    id: uuid.UUID
    institution_id: uuid.UUID
    program_id: uuid.UUID | None
    title: str
    category: str
    source_type: str
    content_hash: str
    version: int
    status: str
    uploaded_by: uuid.UUID
    valid_until: date | None
    owner: str | None
    valid_from: date | None
    review_due: date | None
    review_state: str
    published_version: int | None
    review_basis: str | None
    reviewed_at: datetime | None
    institution_confirmed_on: date | None
    institution_confirmed_by: str | None
    created_at: datetime
    updated_at: datetime
    last_sync: SyncOut | None = None  # SA-94: the latest indexing run, empty if never queued
