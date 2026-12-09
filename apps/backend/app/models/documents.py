"""SA-14 — Documents and synchronisation."""

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamped, uuid_pk
from app.models.enums import document_source, document_status, sync_status, sync_trigger

EMBEDDING_DIMENSION = 1024  # bge-m3; a change of model dimension needs a migration (SA-14)

# SA-93 — the categories a manager can give a document (migration 0018 states the same list).
DOCUMENT_CATEGORIES = (
    "reglement",
    "fiche_formation",
    "frais",
    "calendrier",
    "admission",
    "faq",
    "autre",
)


class Document(Timestamped, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("institution_id", "source_uri"),
        CheckConstraint(
            "review_state IN ('pending', 'approved', 'published', 'rejected')", name="review_state"
        ),
        CheckConstraint(
            "published_version IS NULL OR review_basis IN ('bulk', 'admin')",
            name="publication_basis",
        ),
        CheckConstraint(
            "category IN ('reglement', 'fiche_formation', 'frais', 'calendrier', 'admission',"
            " 'faq', 'autre')",
            name="category",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    institution_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("institutions.id", ondelete="RESTRICT")
    )
    program_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(30), server_default="autre", index=True)
    source_type: Mapped[str] = mapped_column(document_source)
    source_uri: Mapped[str] = mapped_column(String(500))
    content_hash: Mapped[str] = mapped_column(CHAR(64))
    # Last version indexed successfully; 0 until the first indexing succeeds.
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(document_status, server_default="active")
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # T22: past this day the document is no longer searched. The owner is a service or a role.
    valid_until: Mapped[date | None]
    owner: Mapped[str | None] = mapped_column(String(120))
    valid_from: Mapped[date | None]
    review_due: Mapped[date | None]
    # Students get `published_version` only; `review_state` is that of the latest version, which
    # may be a replacement still under review. The basis and the confirmation below describe the
    # published version: "admin", a person reviewed it; "bulk", loaded without individual review.
    published_version: Mapped[int | None]
    review_state: Mapped[str] = mapped_column(String(20), server_default="pending")
    review_basis: Mapped[str | None] = mapped_column(String(20))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A confirmation given by the institution itself, never implied by the review above.
    institution_confirmed_on: Mapped[date | None]
    institution_confirmed_by: Mapped[str | None] = mapped_column(String(120))


def student_visible() -> list:
    """The conditions a document must meet before anything of it reaches a student.

    The vector search (services/retrieval.py) states the same rule in SQL.
    """
    today = func.current_date()
    return [
        Document.status == "active",
        Document.published_version.is_not(None),
        or_(Document.valid_from.is_(None), Document.valid_from <= today),
        or_(Document.valid_until.is_(None), Document.valid_until >= today),
    ]


class DocumentFragment(Timestamped, Base):
    __tablename__ = "document_fragments"
    __table_args__ = (
        UniqueConstraint("document_id", "document_version", "position"),
        # Search only sees the current version (SA-14 §4).
        Index(
            "ix_document_fragments_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=text("is_current"),
        ),
        Index("ix_document_fragments_content_tsv", "content_tsv", postgresql_using="gin"),
        Index("ix_document_fragments_institution_id_program_id", "institution_id", "program_id"),
        CheckConstraint("page_number > 0", name="page_number"),
        # One version visible to search: a single current fragment per position (SA-50).
        Index(
            "uq_document_fragments_current_position",
            "document_id",
            "position",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"))
    # Copies of the document's columns, so search filters without a join (no foreign key).
    institution_id: Mapped[uuid.UUID]
    program_id: Mapped[uuid.UUID | None]
    document_version: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    section_title: Mapped[str | None] = mapped_column(String(255))
    # Page of the source PDF (SA-44); empty for sources without pages.
    page_number: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSION))
    # 'simple' (French, Arabic and Arabizi mixed), folded by sc_fold, section title weighted A
    # (migration 0011).
    content_tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('simple'::regconfig, sc_fold(coalesce(section_title, ''))),"
            " 'A') || setweight(to_tsvector('simple'::regconfig, sc_fold(content)), 'D')",
            persisted=True,
        ),
    )
    is_current: Mapped[bool] = mapped_column(server_default=text("false"))


class DocumentSync(Timestamped, Base):
    __tablename__ = "document_syncs"
    __table_args__ = (
        CheckConstraint(
            "status <> 'succeeded' OR fragments_count IS NOT NULL", name="fragments_count"
        ),
        CheckConstraint("status <> 'failed' OR error_message IS NOT NULL", name="error_message"),
        # One synchronisation in progress per document.
        Index(
            "uq_document_syncs_one_in_progress",
            "document_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"), index=True
    )
    document_version: Mapped[int] = mapped_column(Integer)
    trigger_type: Mapped[str] = mapped_column(sync_trigger)
    status: Mapped[str] = mapped_column(sync_status, server_default="pending")
    embedding_model: Mapped[str] = mapped_column(String(100))
    # File indexed by this synchronisation (SA-42 never overwrites files); a citation opens it.
    source_uri: Mapped[str | None] = mapped_column(String(500))
    fragments_count: Mapped[int | None] = mapped_column(Integer)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
