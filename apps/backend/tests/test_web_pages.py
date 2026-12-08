"""T16 and T17: quality warnings, and official web pages published only once approved."""

import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.indexing_worker import indexing_config
from app.models import Document
from app.services.documents import ConflictError, publish_new_version
from app.services.indexing import queue_reindex
from app.services.quality import SourceText, quality_issues
from app.services.web_pages import CachedVectors, apply_pages, plan_pages
from tests.factories import insert
from tests.indexing_support import fake_vector, make_pdf

URL = "https://iit.tn/licence-informatique/"
LINES = ["Licence en informatique", "La formation dure trois ans et ouvre en septembre."]


def source(key: str, title: str, text_: str, url: str | None = None) -> SourceText:
    return SourceText(key, title, url, text_)


def test_the_known_defects_are_reported() -> None:
    body = " ".join(f"mot{i}" for i in range(60))
    issues = quality_issues(
        [
            source("a", "Présentation", "Lorem ipsum dolor sit amet " + body[:80]),
            source("b", "Licence Transport", body, "https://isb.tn/licence-ingenierie-financiere/"),
            source("c", "Vie étudiante", body),
            source("d", "Trop court", "deux mots"),
        ]
    )

    assert {"placeholder_text"} <= {i.kind for i in issues["a"]}
    assert {"title_mismatch", "duplicate"} <= {i.kind for i in issues["b"]}
    assert [i.detail for i in issues["c"] if i.kind == "duplicate"] == ["Licence Transport"]
    assert [i.kind for i in issues["d"]] == ["very_short"]


def corpus(folder: Path, lines: list[str]) -> Path:
    (folder / "pdf").mkdir(parents=True, exist_ok=True)
    (folder / "pdf" / "page.pdf").write_bytes(make_pdf([lines]))
    page = {
        "pdf": "page.pdf",
        "title": "Licence en informatique",
        "institution": "IIT",
        "kind": "official",
        "status": "active",
        "source_url": URL,
        "collected_on": "2026-12-06",
        "sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest(),
    }
    (folder / "documents.json").write_text(json.dumps({URL: page}), "utf-8")
    return folder


class Anything(dict):
    """A cache that knows every text."""

    def get(self, key, default=None):
        return fake_vector(key)


@pytest.fixture
def staff(conn: Connection, catalog: dict) -> object:
    return insert(conn, "users", email="import@test.tn", password_hash="x", role="admin")


def run(conn: Connection, tmp_path: Path, staff, folder: Path, approved: set[str], cache=None):
    settings = get_settings().model_copy(update={"documents_dir": tmp_path / "store"})
    config = indexing_config(settings)
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        outcome = apply_pages(
            session,
            folder,
            approved,
            staff,
            config,
            CachedVectors("bge-m3", Anything() if cache is None else cache),
            max_bytes=10_000_000,
        )
        return outcome, plan_pages(session, folder)


def count(conn: Connection, query: str):
    return conn.execute(text(query)).scalar()


def test_nothing_is_published_without_approval(conn, tmp_path, staff) -> None:
    folder = corpus(tmp_path / "pages", LINES)

    outcome, plan = run(conn, tmp_path, staff, folder, approved=set())

    assert outcome == {} and [row.state for row in plan] == ["nouveau"]
    assert count(conn, "SELECT count(*) FROM documents") == 0


def test_an_approved_page_is_cited_by_its_address_and_not_imported_twice(
    conn, tmp_path, staff
) -> None:
    folder = corpus(tmp_path / "pages", LINES)

    outcome, plan = run(conn, tmp_path, staff, folder, approved={URL})
    again, _ = run(conn, tmp_path, staff, folder, approved={URL})

    assert outcome == {"succeeded": 1} and again == {}
    assert [row.state for row in plan] == ["inchangé"]
    row = conn.execute(text("SELECT source_type, source_uri, version FROM documents")).one()
    assert tuple(row) == ("web_page", URL, 1)


def test_an_imported_page_waits_for_review_like_an_upload(conn, tmp_path, staff) -> None:
    run(conn, tmp_path, staff, corpus(tmp_path / "pages", LINES), approved={URL})

    row = conn.execute(text("SELECT review_state, published_version FROM documents")).one()
    assert tuple(row) == ("pending", None)


def test_a_changed_page_becomes_a_new_version(conn, tmp_path, staff) -> None:
    run(conn, tmp_path, staff, corpus(tmp_path / "pages", LINES), approved={URL})
    conn.execute(  # published after review
        text(
            "UPDATE documents SET review_state = 'published', review_basis = 'admin', "
            "published_version = version"
        )
    )
    folder = corpus(tmp_path / "pages", [LINES[0], "La formation dure désormais quatre ans."])

    outcome, _ = run(conn, tmp_path, staff, folder, approved={URL})

    assert outcome == {"succeeded": 1}
    assert count(conn, "SELECT version FROM documents") == 2
    current = "SELECT content FROM document_fragments WHERE is_current"
    # Students keep the published text until the new one is published.
    assert "quatre ans" not in count(conn, current)
    row = conn.execute(text("SELECT review_state, published_version FROM documents")).one()
    assert tuple(row) == ("pending", 1)


def test_a_vector_missing_from_the_cache_waits_for_the_worker(conn, tmp_path, staff) -> None:
    folder = corpus(tmp_path / "pages", LINES)

    outcome, _ = run(conn, tmp_path, staff, folder, approved={URL}, cache={})

    assert outcome == {"retry": 1}
    assert count(conn, "SELECT status FROM document_syncs") == "pending"


def test_reindexing_a_web_page_reads_its_file_not_its_address(conn, tmp_path, staff) -> None:
    run(conn, tmp_path, staff, corpus(tmp_path / "pages", LINES), approved={URL})
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        assert queue_reindex(session, "autre-modele", "all") == 1

    queued = count(conn, "SELECT source_uri FROM document_syncs WHERE status = 'pending'")

    assert queued.endswith(".pdf") and (tmp_path / "store" / queued).is_file()


def test_a_web_page_does_not_take_an_uploaded_version(conn, tmp_path, staff) -> None:
    run(conn, tmp_path, staff, corpus(tmp_path / "pages", LINES), approved={URL})
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        document = session.scalar(select(Document))
        with pytest.raises(ConflictError):
            publish_new_version(session, None, None, document, upload=None)
