"""T17 — Official web pages as versioned documents, published only once a person approved them.

Input: the folder of the page collector (`documents.json` and `pdf/`). The citation points at
the page address; the indexed file is the PDF of what was collected, so an answer can be traced
to the exact text. A page whose content hash did not change is never indexed again.
"""

import json
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentSync, Institution
from app.services.document_storage import save_pdf
from app.services.embeddings import EmbeddingUnavailableError
from app.services.indexing import IndexingConfig, index_sync
from app.services.quality import SourceText, quality_issues
from app.services.text_extraction import extract_pages


class CachedVectors:
    """Vectors already computed for exactly the same text; a miss waits for the worker."""

    def __init__(self, model: str, vectors: Mapping[str, list[float]]) -> None:
        self.model = model
        self._vectors = vectors

    def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        found = [self._vectors.get(text) for text in texts]
        if any(vector is None for vector in found):
            raise EmbeddingUnavailableError("Vecteur absent du cache : indexation à faire")
        return found


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    institution: str
    state: str  # nouveau, modifié, inchangé, ignoré
    issues: str


def _manifest(folder: Path) -> list[dict]:
    return list(json.loads((folder / "documents.json").read_text("utf-8")).values())


def _existing(session: Session, institution_id: uuid.UUID, url: str) -> Document | None:
    return session.scalar(
        select(Document).where(
            Document.institution_id == institution_id, Document.source_uri == url
        )
    )


def _institutions(session: Session) -> dict[str, uuid.UUID]:
    return {code: key for key, code in session.execute(select(Institution.id, Institution.code))}


def _state(session: Session, page: dict, institutions: dict[str, uuid.UUID]) -> str:
    institution = institutions.get(page["institution"])
    if institution is None or page.get("kind") != "official" or page.get("status") != "active":
        return "ignoré"
    document = _existing(session, institution, page["source_url"])
    if document is None:
        return "nouveau"
    if document.status != "active":
        return "ignoré"  # a document withdrawn by the staff stays withdrawn
    return "inchangé" if document.content_hash == page["sha256"] else "modifié"


def plan_pages(session: Session, folder: Path, max_pages: int = 500) -> list[Page]:
    """What an import would do, with the quality warnings, for a person to review."""
    pages = _manifest(folder)
    institutions = _institutions(session)
    texts = [
        SourceText(
            page["source_url"],
            page["title"],
            page["source_url"],
            " ".join(p.text for p in extract_pages(folder / "pdf" / page["pdf"], max_pages)),
        )
        for page in pages
    ]
    issues = quality_issues(texts)
    return [
        Page(
            url=page["source_url"],
            title=page["title"],
            institution=page["institution"],
            state=_state(session, page, institutions),
            issues=" ".join(sorted({i.kind for i in issues.get(page["source_url"], [])})),
        )
        for page in pages
    ]


def apply_pages(
    session: Session,
    folder: Path,
    approved: set[str],
    user_id: uuid.UUID,
    config: IndexingConfig,
    embed: CachedVectors,
    max_bytes: int,
    preview: bool = False,
) -> dict[str, int]:
    """Imports the selected pages that are new or changed; returns the indexing outcomes.

    Like an upload, an imported page waits for review: students keep the published version.
    `preview` (preview database only) publishes pages never published before, marked "bulk".
    """
    outcomes: Counter[str] = Counter()
    institutions = _institutions(session)
    for page in _manifest(folder):
        url = page["source_url"]
        if url not in approved or _state(session, page, institutions) not in ("nouveau", "modifié"):
            continue
        institution = institutions[page["institution"]]
        with (folder / "pdf" / page["pdf"]).open("rb") as upload:
            stored = save_pdf(upload, config.documents_dir, institution, max_bytes)
        document = _existing(session, institution, url)
        if document is None:
            document = Document(
                institution_id=institution,
                title=page["title"][:200],
                source_type="web_page",
                source_uri=url,
                content_hash=page["sha256"],
                uploaded_by=user_id,
            )
            session.add(document)
            session.flush()
        document.content_hash = page["sha256"]
        document.review_state = "pending"
        document.reviewed_by = document.reviewed_at = None
        if preview and document.published_version is None:
            document.review_state, document.review_basis = "published", "bulk"
        last = session.scalar(
            select(func.max(DocumentSync.document_version)).where(
                DocumentSync.document_id == document.id
            )
        )
        sync = DocumentSync(
            document_id=document.id,
            document_version=(last or 0) + 1,
            source_uri=stored.source_uri,
            trigger_type="update" if last else "upload",
            status="running",
            started_at=datetime.now(UTC),
            embedding_model=embed.model,
            requested_by=user_id,
        )
        session.add(sync)
        session.commit()
        outcomes[index_sync(session, sync, config, embed)] += 1
    return dict(outcomes)
